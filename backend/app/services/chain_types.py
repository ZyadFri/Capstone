"""Explicit contracts for single-artifact and text workflow connections."""
TEXT_CAPABILITIES={"extract_pdf","summarize","translate","ocr","mask_text","transcribe"}
SINGLE_FILES={
    "pdf_split":{"pdf"}, "pdf_compress":{"pdf"}, "pdf_merge":{"pdf"},
    "image_resize":{"image"}, "image_compress":{"image"}, "image_convert":{"image"},
    "clean_csv":{"csv","table"}, "chart_csv":{"image"}, "qr_code":{"image"},
    "text_to_speech":{"audio"}, "remove_background":{"image"}, "detect_objects":{"image"},
    "zip_create":{"zip"}, "make_document":{"pdf"}, "convert_table":{"csv","table"},
}

def can_chain(capability, input_type):
    if input_type=="text":
        return capability in TEXT_CAPABILITIES
    return capability in SINGLE_FILES and (input_type=="file" or input_type in SINGLE_FILES[capability])

def configure_output(capability, options, required_types):
    opts=dict(options)
    if capability=="make_document" and "pdf" in required_types:
        if opts.get("format","PDF")!="PDF":
            raise ValueError("Select PDF output because a downstream task requires a PDF")
        opts["format"]="PDF"
    if capability=="convert_table" and "csv" in required_types:
        if opts.get("format","CSV")!="CSV":
            raise ValueError("Select CSV output because a downstream task requires CSV")
        opts["format"]="CSV"
    return opts
