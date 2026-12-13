"""Small mathematical expression interpreter; no eval/exec, imports, attributes or indexing."""
import ast
from fractions import Fraction

from .auth import AccessError
from .targets import exact

VARIABLES = {"result","target","achievement","base_incentive"}
FUNCTIONS = {"min":min,"max":max,"abs":abs}


def parse(expression: str):
    if not isinstance(expression,str) or len(expression)>2000:
        raise AccessError(422,"Fórmula inválida")
    try:
        tree = ast.parse(expression,mode="eval")
    except (SyntaxError,ValueError,RecursionError):
        raise AccessError(422,"Sintaxis de fórmula inválida") from None
    if len(list(ast.walk(tree)))>128:
        raise AccessError(422,"Fórmula demasiado compleja")
    allowed = (ast.Expression,ast.BinOp,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.UnaryOp,ast.USub,ast.UAdd,
               ast.Name,ast.Load,ast.Constant,ast.Call,ast.IfExp,ast.Compare,ast.Lt,ast.LtE,ast.Gt,ast.GtE,ast.Eq,ast.NotEq)
    for node in ast.walk(tree):
        if not isinstance(node,allowed):
            raise AccessError(422,"Operación de fórmula no permitida")
        if isinstance(node,ast.Name) and node.id not in VARIABLES | FUNCTIONS.keys():
            raise AccessError(422,"Variable no permitida")
        if isinstance(node,ast.Constant) and (type(node.value) not in (int,float) or len(str(node.value))>50):
            raise AccessError(422,"Constante inválida")
        if isinstance(node,ast.Call) and (not isinstance(node.func,ast.Name) or node.func.id not in FUNCTIONS or node.keywords
            or not 1 <= len(node.args) <= 8 or (node.func.id=="abs" and len(node.args)!=1)):
            raise AccessError(422,"Función no permitida")
    return tree


def evaluate(expression: str, values: dict) -> Fraction:
    tree = parse(expression)
    if set(values)!=VARIABLES:
        raise AccessError(422,"Variables de simulación inválidas")
    values = {key:exact(value) for key,value in values.items()}

    def visit(node,depth=0):
        if depth>20:
            raise AccessError(422,"Fórmula demasiado profunda")
        step = lambda child:visit(child,depth+1)
        if isinstance(node,ast.Expression):
            return step(node.body)
        if isinstance(node,ast.Constant):
            return exact(str(node.value))
        if isinstance(node,ast.Name):
            if node.id not in values:
                raise AccessError(422,"Función usada como variable")
            return values[node.id]
        if isinstance(node,ast.UnaryOp):
            value = step(node.operand)
            return -value if isinstance(node.op,ast.USub) else value
        if isinstance(node,ast.BinOp):
            left,right = step(node.left),step(node.right)
            if isinstance(node.op,ast.Add): result = left+right
            elif isinstance(node.op,ast.Sub): result = left-right
            elif isinstance(node.op,ast.Mult): result = left*right
            else:
                if right==0:
                    raise AccessError(422,"División por cero")
                result = left/right
            if result.numerator.bit_length()>4096 or result.denominator.bit_length()>4096:
                raise AccessError(422,"Resultado de fórmula fuera de límites")
            return result
        if isinstance(node,ast.Call):
            args = [step(arg) for arg in node.args]
            if node.func.id=="abs": return abs(args[0])
            return min(args) if node.func.id=="min" else max(args)
        if isinstance(node,ast.Compare):
            left = step(node.left)
            for op,other in zip(node.ops,node.comparators):
                right = step(other)
                ok = left<right if isinstance(op,ast.Lt) else left<=right if isinstance(op,ast.LtE) else left>right if isinstance(op,ast.Gt) else left>=right if isinstance(op,ast.GtE) else left==right if isinstance(op,ast.Eq) else left!=right
                if not ok: return False
                left = right
            return True
        if isinstance(node,ast.IfExp):
            if not isinstance(node.test,ast.Compare):
                raise AccessError(422,"Condición requiere comparación explícita")
            return step(node.body if step(node.test) else node.orelse)
        raise AccessError(422,"Fórmula inválida")

    result = visit(tree)
    if type(result) is bool:
        raise AccessError(422,"Fórmula debe devolver un importe")
    return result


def money_cents(value: Fraction, mode: str) -> int:
    if mode not in {"half_up","half_even"}:
        raise AccessError(422,"Debe configurar el redondeo monetario")
    scaled = abs(value)*100
    quotient,remainder = divmod(scaled.numerator,scaled.denominator)
    if remainder*2>scaled.denominator or (remainder*2==scaled.denominator and (mode=="half_up" or quotient%2)):
        quotient += 1
    return quotient if value>=0 else -quotient


LEGACY_EXPRESSION = ("base_incentive * (0 if achievement < 0.5 else 0.5 if achievement < 0.6 else "
    "0.6 if achievement < 0.7 else 0.7 if achievement < 0.8 else 0.8 if achievement < 0.9 else "
    "0.9 if achievement < 0.95 else 1 if achievement <= 1 else min(achievement,1.5))")
