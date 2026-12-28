"""ContraScope: which skipped checks would have changed your agent's decision?"""

from contrascope.audit import audit
from contrascope.model import Agent, Case, Check, ToolFailed
from contrascope.report import Report
from contrascope.stats import Verdict
from contrascope.transcript import Call

__all__ = ["Agent", "Call", "Case", "Check", "Report", "ToolFailed", "Verdict", "audit"]
