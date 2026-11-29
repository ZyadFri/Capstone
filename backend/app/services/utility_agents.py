"""Local utility execution. Never evaluates submitted code or writes archive paths to disk."""
import ast
import base64
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from functools import lru_cache

MAX_OUTPUT = 12 * 1024 * 1024
MAX_EXPANDED = 30 * 1024 * 1024


class UtilityError(ValueError):
    pass


def artifact(name, mime, data):
    if len(data) > MAX_OUTPUT:
        raise UtilityError("Generated file exceeds 12 MB; use a smaller input.")
    return {"name": Path(name).name, "mime": mime, "base64": base64.b64encode(data).decode("ascii")}


def result_file(name, mime, data, **meta):
    return {"type": "file", "files": [artifact(name, mime, data)], **meta}


def choice(options, key, allowed, default):
    value = options.get(key, default)
    if value not in allowed:
        raise UtilityError("Invalid " + key + "; choose " + ", ".join(allowed))
    return value


def number(options, key, default, low, high):
    try:
        value = int(options.get(key, default))
    except (ValueError, TypeError):
        raise UtilityError("Invalid " + key) from None
    if not low <= value <= high:
        raise UtilityError(f"{key} must be between {low} and {high}")
    return value


def image(asset):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 25_000_000
    im = Image.open(io.BytesIO(asset.content))
    if im.width * im.height > 25_000_000:
        raise UtilityError("Image is too large.")
    return ImageOps.exif_transpose(im).copy()


def archive_entries(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        entries = [i for i in z.infolist() if not i.is_dir()]
        if not entries or len(entries) > 30 or sum(i.file_size for i in entries) > MAX_EXPANDED:
            raise UtilityError("ZIP must contain 1–30 files and at most 30 MB expanded data.")
        # Never extract to disk; discard unsafe paths and reject symlinks.
        for i in entries:
            if (i.external_attr >> 16) & 0o170000 == 0o120000 or i.flag_bits & 1:
                raise UtilityError("Encrypted files and symbolic links are not supported.")
        return [(Path(i.filename.replace("\\", "/")).name, z.read(i)) for i in entries]


def table(asset):
    import pandas as pd
    suffix = Path(asset.filename).suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(io.BytesIO(asset.content))
    if suffix == ".xlsx":
        # XLSX is itself a ZIP; bound expansion before opening it.
        with zipfile.ZipFile(io.BytesIO(asset.content)) as z:
            if sum(x.file_size for x in z.infolist()) > MAX_EXPANDED:
                raise UtilityError("Workbook is too large when expanded.")
        return pd.read_excel(io.BytesIO(asset.content), engine="openpyxl")
    if suffix == ".json":
        return pd.read_json(io.BytesIO(asset.content))
    raise UtilityError("Use CSV, JSON records or XLSX.")


def math_expression(text, op):
    # Restricted AST: no eval, attribute access, imports, or arbitrary function calls.
    import sympy as sp
    x = sp.Symbol("x")
    names = {"x": x, "pi": sp.pi, "e": sp.E}
    functions = {"sin": sp.sin, "cos": sp.cos, "tan": sp.tan, "sqrt": sp.sqrt, "exp": sp.exp, "log": sp.log, "abs": sp.Abs}
    def parse(s):
        if len(s) > 180:
            raise UtilityError("Expression is too long.")
        node = ast.parse(s.strip().replace("^", "**"), mode="eval")
        if sum(1 for _ in ast.walk(node)) > 55:
            raise UtilityError("Expression is too complex.")
        def walk(n):
            if isinstance(n, ast.Constant) and type(n.value) in (int, float) and abs(n.value) <= 1000000:
                return sp.Rational(str(n.value))
            if isinstance(n, ast.Name) and n.id in names:
                return names[n.id]
            if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
                return walk(n.operand) * (-1 if isinstance(n.op, ast.USub) else 1)
            if isinstance(n, ast.BinOp):
                a, b = walk(n.left), walk(n.right)
                if isinstance(n.op, ast.Add): return a+b
                if isinstance(n.op, ast.Sub): return a-b
                if isinstance(n.op, ast.Mult): return a*b
                if isinstance(n.op, ast.Div): return a/b
                if isinstance(n.op, ast.Pow) and b.is_Integer and abs(b) <= 6 and (a.has(x) or (a.is_number and abs(a) <= 1000)):
                    return a**b
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in functions and len(n.args)==1 and not n.keywords:
                return functions[n.func.id](walk(n.args[0]), evaluate=False)
            raise UtilityError("Use elementary arithmetic and functions of x; unsupported expression.")
        return walk(node.body)
    if op == "solve":
        parts = text.split("=")
        if len(parts) != 2:
            raise UtilityError("Enter an equation such as x^2=4.")
        expr = parse(parts[0])-parse(parts[1])
        if not expr.is_polynomial(x) or sp.Poly(expr, x).degree() > 4:
            raise UtilityError("Only polynomial equations up to degree 4 are supported.")
        answer = sp.solve(expr, x)
    else:
        expr = parse(text)
        if op == "derivative": answer = sp.diff(expr, x)
        elif op == "integral":
            if not expr.is_polynomial(x):
                raise UtilityError("Integration currently supports polynomials only.")
            answer = sp.integrate(expr, x)
        else: answer = expr
    return {"type":"report","text":str(answer),"operation":op,"expression":text}


@lru_cache(maxsize=1)
def whisper_model():
    from faster_whisper import WhisperModel
    return WhisperModel("tiny", device="cpu", compute_type="int8")


@lru_cache(maxsize=1)
def yolo_model():
    from ultralytics import YOLO
    return YOLO("yolo11n.pt")


@lru_cache(maxsize=1)
def rembg_session():
    from rembg import new_session
    return new_session("u2netp")


def execute_utility(agent_id, capability, text, asset, options):
    import pandas as pd
    if capability == "ocr":
        import pytesseract
        from PIL import ImageOps
        im = image(asset).convert("L")
        if agent_id == "fast-ocr":
            im.thumbnail((1000,1000))
        elif agent_id == "smart-ocr":
            im = ImageOps.autocontrast(im)
            if max(im.size) < 1400:
                im = im.resize((im.width*2,im.height*2))
        windows = Path(os.environ.get("ProgramFiles", "C:/Program Files"), "Tesseract-OCR", "tesseract.exe")
        if not shutil.which("tesseract") and windows.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(windows)
        extracted = pytesseract.image_to_string(im, lang="eng", timeout=30).strip()
        if not extracted: raise UtilityError("No readable text detected.")
        return {"type":"document_text","text":extracted,"method":"Tesseract OCR"}
    if capability.startswith("pdf_"):
        import pymupdf as fitz
        with fitz.open() as out:
            if capability == "pdf_merge":
                entries = archive_entries(asset.content)
                if any(not n.lower().endswith(".pdf") for n,_ in entries):
                    raise UtilityError("ZIP must contain only PDF files.")
                for name, data in entries:
                    with fitz.open(stream=data, filetype="pdf") as doc:
                        out.insert_pdf(doc)
                data = out.tobytes(garbage=4, deflate=True)
            else:
                with fitz.open(stream=asset.content, filetype="pdf") as doc:
                    if capability == "pdf_split":
                        start = number(options,"start",1,1,len(doc)); end = number(options,"end",len(doc),start,len(doc))
                        out.insert_pdf(doc, from_page=start-1,to_page=end-1)
                        data = out.tobytes(garbage=4,deflate=True)
                    else:
                        data = doc.tobytes(garbage=4,deflate=True)
                        if len(data)>len(asset.content): data=asset.content
            return result_file("processed.pdf","application/pdf",data)
    if capability.startswith("image_"):
        im = image(asset)
        fmt = choice(options,"format",["PNG","JPEG","WEBP"],"JPEG" if capability=="image_compress" else "PNG")
        if capability == "image_resize":
            width=number(options,"width",800,1,4000); height=number(options,"height",800,1,4000)
            im.thumbnail((width,height))
        quality=number(options,"quality",75,10,100)
        if fmt=="JPEG" and im.mode!="RGB": im=im.convert("RGB")
        buf=io.BytesIO(); im.save(buf,format=fmt,quality=quality,optimize=True)
        return result_file("image."+("jpg" if fmt=="JPEG" else fmt.lower()),"image/"+("jpeg" if fmt=="JPEG" else fmt.lower()),buf.getvalue(),width=im.width,height=im.height)
    if capability == "clean_csv":
        df=table(asset); before=len(df); df=df.drop_duplicates()
        strategy=choice(options,"missing",["keep","drop","impute"],"impute" if agent_id=="smart-clean" else "keep")
        if strategy=="drop": df=df.dropna()
        elif strategy=="impute":
            for col in df.columns:
                series=df[col]; valid=series.dropna()
                if not valid.empty:
                    fill=valid.median() if pd.api.types.is_numeric_dtype(series) else valid.mode().iloc[0]
                    df[col]=series.fillna(fill)
        return result_file("cleaned.csv","text/csv",df.to_csv(index=False).encode(),rows_before=before,rows_after=len(df))
    if capability == "chart_csv":
        from matplotlib.figure import Figure
        df=table(asset); kind=choice(options,"chart",["bar","line","scatter","histogram"],"bar")
        nums=list(df.select_dtypes(include="number").columns)
        if not nums: raise UtilityError("CSV must contain a numeric column.")
        y=options.get("y") or nums[0]; x=options.get("x") or str(df.columns[0])
        if x not in df or y not in nums: raise UtilityError("Choose valid column names; Y must be numeric.")
        sample=df.head(500); fig=Figure(figsize=(8,4.5)); ax=fig.subplots()
        if kind=="histogram": ax.hist(df[y].dropna().head(10000),bins=25)
        elif kind=="scatter":
            if x not in nums: raise UtilityError("Scatter X must be numeric.")
            ax.scatter(sample[x],sample[y],s=12)
        elif kind=="line": ax.plot(sample[x],sample[y])
        else: ax.bar(sample[x].astype(str).head(30),sample[y].head(30)); ax.tick_params(axis="x",labelrotation=45)
        ax.set_title(str(options.get("title") or y)[:100]); ax.set_ylabel(y); fig.tight_layout(); buf=io.BytesIO(); fig.savefig(buf,format="png",dpi=120)
        return result_file("chart.png","image/png",buf.getvalue())
    if capability=="convert_table":
        df=table(asset); fmt=choice(options,"format",["CSV","JSON","XLSX"],"JSON")
        if fmt=="CSV": return result_file("converted.csv","text/csv",df.to_csv(index=False).encode())
        if fmt=="JSON": return result_file("converted.json","application/json",df.to_json(orient="records",force_ascii=False,indent=2).encode())
        # Disable formula injection when exporting spreadsheet cells.
        for col in df.select_dtypes(include=["object","string"]).columns:
            df[col]=df[col].map(lambda v: "'"+v if isinstance(v,str) and v.startswith(("=","+","-","@")) else v)
        buf=io.BytesIO(); df.to_excel(buf,index=False,engine="openpyxl")
        return result_file("converted.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",buf.getvalue())
    if capability=="check_code":
        try: ast.parse(text)
        except SyntaxError as exc: return {"type":"report","text":f"Syntax error on line {exc.lineno}: {exc.msg}","issues":[{"line":exc.lineno,"message":exc.msg}]}
        proc=subprocess.run([sys.executable,"-m","ruff","check","--isolated","--output-format","json","--stdin-filename","input.py","-"],input=text,text=True,capture_output=True,timeout=10)
        if proc.returncode not in (0,1): raise UtilityError("Ruff linting failed.")
        issues=json.loads(proc.stdout)
        return {"type":"report","text":f"Python syntax valid. {len(issues)} lint issue(s).","issues":issues}
    if capability=="qr_code":
        import qrcode
        if len(text.encode())>1800: raise UtilityError("QR content is too long.")
        buf=io.BytesIO(); qrcode.make(text).save(buf,format="PNG")
        return result_file("qr.png","image/png",buf.getvalue())
    if capability=="text_to_speech":
        if len(text)>3000: raise UtilityError("Speech input is limited to 3,000 characters.")
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"speech.wav"
            if os.name=="nt":
                # Use Windows speech synthesis via a separate process; text is read from a local file.
                source=Path(tmp)/"input.txt"; source.write_text(text,encoding="utf-8")
                script=Path(tmp)/"speak.ps1"
                script.write_text("param($source,$target)\nAdd-Type -AssemblyName System.Speech\n$s=New-Object System.Speech.Synthesis.SpeechSynthesizer\n$s.SetOutputToWaveFile($target)\n$s.Speak([IO.File]::ReadAllText($source))\n$s.Dispose()\n",encoding="utf-8")
                subprocess.run(["powershell.exe","-NoProfile","-File",str(script),str(source),str(target)],check=True,timeout=45,capture_output=True)
            else:
                subprocess.run([shutil.which("espeak-ng") or shutil.which("espeak"),"-w",str(target),"--stdin"],input=text.encode(),check=True,timeout=45,capture_output=True)
            data=target.read_bytes()
            if len(data)<44: raise UtilityError("Speech engine returned no audio.")
            return result_file("speech.wav","audio/wav",data)
    if capability=="math": return math_expression(text,choice(options,"operation",["evaluate","solve","derivative","integral"],"evaluate"))
    if capability=="text_stats":
        words=re.findall(r"\b[\w'-]+\b",text.lower()); counts=Counter(words)
        return {"type":"report","text":f"{len(words)} words · {len(text)} characters","words":len(words),"characters":len(text),"sentences":len(re.findall(r"[.!?]+",text)),"top_words":dict(counts.most_common(20))}
    if capability=="make_document":
        fmt=choice(options,"format",["DOCX","PDF"],"DOCX"); title=str(options.get("title") or "Document")[:100]; buf=io.BytesIO()
        if fmt=="DOCX":
            from docx import Document
            doc=Document(); doc.add_heading(title,0)
            for line in text.splitlines(): doc.add_paragraph(line)
            doc.save(buf); return result_file("document.docx","application/vnd.openxmlformats-officedocument.wordprocessingml.document",buf.getvalue())
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from xml.sax.saxutils import escape
        styles=getSampleStyleSheet(); story=[Paragraph(escape(title),styles["Title"])]
        for line in text.splitlines(): story.extend([Paragraph(escape(line),styles["BodyText"]),Spacer(1,5)])
        SimpleDocTemplate(buf).build(story)
        return result_file("document.pdf","application/pdf",buf.getvalue())
    if capability=="unit_convert":
        from pint import UnitRegistry
        # Unit expressions are limited to short plain unit names.
        match=re.fullmatch(r"\s*([-+]?\d+(?:\.\d+)?)\s*([A-Za-z°_ /0-9^*-]{1,45})\s+(?:to|in|en|=)\s+([A-Za-z°_ /0-9^*-]{1,45})\s*",text)
        if not match: raise UtilityError("Use a quantity such as 10 km to miles.")
        value,src,dest=match.groups(); u=UnitRegistry(); converted=u.Quantity(float(value),src.strip()).to(dest.strip())
        return {"type":"report","text":f"{value} {src.strip()} = {converted.magnitude:.10g} {dest.strip()}","value":float(converted.magnitude),"unit":dest.strip()}
    if capability=="mask_text":
        masked,n=re.subn(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}","[EMAIL]",text)
        masked,m=re.subn(r"(?<!\w)\+?\d[\d ().-]{6,}\d(?!\w)","[PHONE]",masked)
        return {"type":"document_text","text":masked,"emails_masked":n,"phone_patterns_masked":m,"warning":"Pattern masking is not guaranteed anonymization."}
    if capability=="zip_create":
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z: z.writestr(Path(asset.filename).name,asset.content)
        return result_file("archive.zip","application/zip",buf.getvalue())
    if capability=="zip_extract":
        entries=archive_entries(asset.content)
        if sum(len(data) for _,data in entries)>MAX_OUTPUT: raise UtilityError("Extracted files exceed 12 MB.")
        return {"type":"file","files":[artifact(name,"application/octet-stream",data) for name,data in entries],"count":len(entries)}
    if capability=="remove_background":
        from rembg import remove
        im=image(asset); out=remove(im,session=rembg_session()); buf=io.BytesIO(); out.save(buf,format="PNG")
        return result_file("transparent.png","image/png",buf.getvalue())
    if capability=="transcribe":
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/("audio"+Path(asset.filename).suffix.lower()); path.write_bytes(asset.content)
            segments,info=whisper_model().transcribe(str(path),beam_size=1)
            records=[{"start":s.start,"end":s.end,"text":s.text.strip()} for s in segments]
        return {"type":"document_text","text":" ".join(r["text"] for r in records),"segments":records,"language":info.language}
    if capability=="detect_objects":
        im=image(asset).convert("RGB"); pred=yolo_model().predict(im,verbose=False,device="cpu",imgsz=640)[0]
        detections=[{"label":pred.names[int(b.cls.item())],"confidence":float(b.conf.item()),"box":b.xyxy.tolist()[0]} for b in pred.boxes]
        from PIL import Image
        buf=io.BytesIO(); Image.fromarray(pred.plot()[:,:,::-1]).save(buf,format="PNG")
        return {"type":"report","text":f"{len(detections)} objects detected","detections":detections,"files":[artifact("detections.png","image/png",buf.getvalue())]}
    if capability=="sentiment":
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        scores=SentimentIntensityAnalyzer().polarity_scores(text); c=scores["compound"]
        return {"type":"report","text":"Positive" if c>=.05 else "Negative" if c<=-.05 else "Neutral","scores":scores,"method":"VADER English lexicon"}
    raise UtilityError("This capability is not implemented.")
