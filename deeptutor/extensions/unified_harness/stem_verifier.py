"""Deterministic STEM sandbox verification gate for Practice mode.

Supports:
  * Numeric / expression equivalence via ``sympy`` when installed, or a safe
    AST-based arithmetic evaluator (never raw ``eval``!).
  * Code verification routed strictly through ``SandboxService`` (refusing to
    run untrusted code directly on the host when no OS-isolated sandbox exists).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
import math
import operator
from typing import Any

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


@dataclass(frozen=True)
class StemVerificationResult:
    verified: bool
    method: str
    submitted: str
    expected: str
    detail: str
    allow_verified_mastery: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "verified": self.verified,
            "method": self.method,
            "submitted": self.submitted,
            "expected": self.expected,
            "detail": self.detail,
            "allow_verified_mastery": self.allow_verified_mastery,
        }


def _safe_eval_arithmetic(expr: str) -> float:
    cleaned = (expr or "").strip().replace("^", "**")
    if not cleaned:
        raise ValueError("Empty expression")
    tree = ast.parse(cleaned, mode="eval")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
        ):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("Exponent exceeds safe limit")
            return float(_SAFE_OPS[type(node.op)](left, right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
            return float(_SAFE_OPS[type(node.op)](_eval(node.operand)))
        if isinstance(node, ast.Name) and node.id in {"pi", "e"}:
            return math.pi if node.id == "pi" else math.e
        raise ValueError(f"Unsupported syntax in arithmetic expression: {type(node).__name__}")

    result = _eval(tree)
    if not math.isfinite(result):
        raise ValueError("Expression evaluated to non-finite number")
    return result


def verify_math_answer(
    submitted: str,
    expected: str,
    *,
    rel_tol: float = 1e-6,
    abs_tol: float = 1e-6,
) -> StemVerificationResult:
    """Verify symbolic or numeric equivalence without using raw ``eval``."""
    sub = (submitted or "").strip()
    exp = (expected or "").strip()
    if not sub or not exp:
        return StemVerificationResult(
            verified=False,
            method="math_empty",
            submitted=sub,
            expected=exp,
            detail="Both submitted and expected answers must be non-empty.",
            allow_verified_mastery=False,
        )

    # Try SymPy first when installed in the runtime environment
    try:
        import sympy as sp  # type: ignore[import-not-found]

        sub_expr = sp.sympify(sub.replace("^", "**"))
        exp_expr = sp.sympify(exp.replace("^", "**"))
        diff = sp.simplify(sub_expr - exp_expr)
        ok = diff == 0
        if not ok:
            try:
                ok = math.isclose(
                    float(sub_expr.evalf()),
                    float(exp_expr.evalf()),
                    rel_tol=rel_tol,
                    abs_tol=abs_tol,
                )
            except Exception:
                ok = False
        return StemVerificationResult(
            verified=bool(ok),
            method="sympy",
            submitted=sub,
            expected=exp,
            detail="Symbolic match verified via SymPy."
            if ok
            else f"Difference simplifies to {diff}.",
            allow_verified_mastery=bool(ok),
        )
    except ImportError:
        pass
    except Exception as exc:
        return StemVerificationResult(
            verified=False,
            method="sympy",
            submitted=sub,
            expected=exp,
            detail=f"Could not parse symbolic expression: {exc}",
            allow_verified_mastery=False,
        )

    # Pure-stdlib safe AST arithmetic fallback
    try:
        sub_val = _safe_eval_arithmetic(sub)
        exp_val = _safe_eval_arithmetic(exp)
        ok = math.isclose(sub_val, exp_val, rel_tol=rel_tol, abs_tol=abs_tol)
        return StemVerificationResult(
            verified=ok,
            method="ast_numeric",
            submitted=sub,
            expected=exp,
            detail=f"Numeric match ({sub_val:.6g} ≈ {exp_val:.6g})."
            if ok
            else f"Expected {exp_val:.6g}, got {sub_val:.6g}.",
            allow_verified_mastery=ok,
        )
    except ValueError as exc:
        # Exact normalized string fallback for simple algebraic tokens
        norm_ok = "".join(sub.lower().split()) == "".join(exp.lower().split())
        if norm_ok:
            return StemVerificationResult(
                verified=True,
                method="exact_normalized",
                submitted=sub,
                expected=exp,
                detail="Exact normalized expression match.",
                allow_verified_mastery=True,
            )
        return StemVerificationResult(
            verified=False,
            method="ast_numeric",
            submitted=sub,
            expected=exp,
            detail=f"Expression could not be verified deterministically: {exc}",
            allow_verified_mastery=False,
        )


async def verify_code_answer(
    code: str,
    test_snippet: str,
    *,
    sandbox_service: Any = None,
) -> StemVerificationResult:
    """Verify learner code strictly through DeepTutor's ``SandboxService``."""
    from deeptutor.services.sandbox.service import SandboxService
    from deeptutor.services.sandbox.spec import ExecRequest, IsolationLevel

    service = sandbox_service or SandboxService()
    level = await service.isolation_level()
    if level == IsolationLevel.OFF:
        return StemVerificationResult(
            verified=False,
            method="sandbox_code",
            submitted=code[:200],
            expected=test_snippet[:200],
            detail="Sandbox backend unavailable; refusing unisolated host code execution.",
            allow_verified_mastery=False,
        )

    combined = f"{code}\n\n{test_snippet}\n"
    req = ExecRequest.of_argv(["python", "-c", combined])
    res = await service.run(req)
    ok = res.ok and res.exit_code == 0
    detail = (
        "Sandbox verification passed."
        if ok
        else (res.error or res.stderr.strip() or f"Exit code {res.exit_code}")
    )
    return StemVerificationResult(
        verified=ok,
        method="sandbox_code",
        submitted=code[:200],
        expected=test_snippet[:200],
        detail=detail[:500],
        allow_verified_mastery=ok,
    )
