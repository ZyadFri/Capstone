"""The deliberately small persistence model for PROMPTLY."""

from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from app.db.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    avatar_path = Column(String, nullable=True)
    bio = Column(Text, nullable=True)
    job_title = Column(String, nullable=True)
    organization = Column(String, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def has_avatar(self) -> bool:
        return bool(self.avatar_path)

# Money is virtual; integer tenths avoid floating-point balance drift.
class CreditWallet(Base):
    __tablename__ = "credit_wallets"
    user_id = Column(Integer, ForeignKey("users.id"), primary_key=True)
    balance_units = Column(Integer, nullable=False, default=2000)


class DiscoveryRequest(Base):
    __tablename__ = "discovery_requests"
    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    request = Column(Text, nullable=False)
    preferences = Column(JSON, nullable=False)
    interpretation = Column(JSON, nullable=False)
    confirmed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class AgentExecution(Base):
    __tablename__ = "agent_executions"
    __table_args__ = (UniqueConstraint("user_id", "request_key", name="uq_agent_execution_request"),)
    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    discovery_id = Column(String(36), ForeignKey("discovery_requests.id"), nullable=False, index=True)
    task_id = Column(String(30), nullable=False)
    agent_id = Column(String(80), nullable=False)
    mode = Column(String(10), nullable=False)
    charged_units = Column(Integer, nullable=False)
    trial_key = Column(String(120), unique=True, nullable=True)
    request_key = Column(String(36), nullable=False)
    result = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class LearningObservation(Base):
    """One actual execution attempt; feedback is stored on the same successful row."""
    __tablename__ = "learning_observations"
    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    execution_id = Column(String(36), ForeignKey("agent_executions.id"), nullable=True, unique=True)
    agent_id = Column(String(80), nullable=False)
    capability = Column(String(80), nullable=False)
    context = Column(JSON, nullable=False)
    elapsed_ms = Column(Integer, nullable=False)
    price_units = Column(Integer, nullable=False)
    charged_units = Column(Integer, nullable=False)
    outcome = Column(String(20), nullable=False)
    rating = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class GuidedPlan(Base):
    """Frozen selections and server-owned initial inputs for a discovery."""
    __tablename__ = "guided_plans"
    discovery_id = Column(String(36), ForeignKey("discovery_requests.id"), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    selections = Column(JSON, nullable=False)
    inputs = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class StudioInput(Base):
    """Private original file stored separately from the history projection."""
    __tablename__ = "studio_inputs"
    discovery_id = Column(String(36), ForeignKey("discovery_requests.id"), primary_key=True)
    data = Column(JSON, nullable=False)
