"""Orientador pedagógico para análise de submissões sem exposição de gabarito."""

from __future__ import annotations

import ast
from collections.abc import Mapping
import json
from typing import Any

import httpx

from app.config import settings
from app.models.content import ConceptDefinition, ExerciseDefinition
from app.services.content_loader import ContentLoader
from app.services.sandbox_runner import SandboxExecutionResult

SOLUTION_FAILURE_THRESHOLD = 3

_ERROR_GUIDANCE: dict[str, dict[str, str]] = {
    "SyntaxError": {
        "title": "Erro de Sintaxe Python",
        "probable_cause": (
            "Há uma construção sintaticamente inválida no código, como parênteses, colchetes ou "
            "aspas sem fechamento, ausência de ':' após def/if/for/class, ou uso de '=' em vez de '=='."
        ),
        "debugging_tip": (
            "Inspecione a linha indicada no stderr e a linha imediatamente anterior procurando "
            "delimitadores não fechados ou palavras-chave incorretas."
        ),
    },
    "IndentationError": {
        "title": "Erro de Indentação",
        "probable_cause": (
            "O recuo de um bloco após ':', função, condicional ou laço não está consistente."
        ),
        "debugging_tip": (
            "Padronize todo o arquivo com exatamente 4 espaços por nível de bloco."
        ),
    },
    "TabError": {
        "title": "Mistura de Tabs e Espaços",
        "probable_cause": (
            "O código combina caracteres de tabulação ('\\t') e espaços na indentação do mesmo bloco."
        ),
        "debugging_tip": (
            "Converta toda a indentação para 4 espaços no editor antes de submeter novamente."
        ),
    },
    "NameError": {
        "title": "Identificador Não Definido",
        "probable_cause": (
            "Uma função, classe ou variável esperada não foi definida, possui erro de grafia no nome "
            "exigido pelo enunciado ou está fora do escopo atual."
        ),
        "debugging_tip": (
            "Confira a assinatura exata solicitada no enunciado e verifique se variáveis foram "
            "inicializadas antes do uso."
        ),
    },
    "TypeError": {
        "title": "Incompatibilidade de Tipos",
        "probable_cause": (
            "Uma operação ou chamada de função recebeu tipo incompatível, quantidade incorreta de "
            "argumentos, ou tentou iterar/indexar sobre um objeto que não suporta essa operação (ex.: None)."
        ),
        "debugging_tip": (
            "Verifique os tipos de entrada e retorno de cada etapa, garantindo que funções sempre "
            "retornem o tipo esperado (e não None implicitamente)."
        ),
    },
    "ValueError": {
        "title": "Valor Inválido para a Operação",
        "probable_cause": (
            "Os tipos estão corretos, mas algum valor está fora do domínio esperado (ex.: parsing "
            "inválido, dimensões incompatíveis ou desempacotamento com tamanho divergente)."
        ),
        "debugging_tip": (
            "Valide pré-condições de entrada (listas vazias, formatos, dimensões e faixas numéricas) "
            "antes de executar conversões ou cálculos."
        ),
    },
    "AssertionError": {
        "title": "Divergência de Comportamento / Saída",
        "probable_cause": (
            "O código executou sem erros de sintaxe ou exceções não tratadas, porém o resultado "
            "retornado ou o estado produzido diferiu do esperado pelas verificações."
        ),
        "debugging_tip": (
            "Compare a saída da sua função nos casos de borda (entrada vazia, elemento único, "
            "valores negativos/zeros e precisão numérica) com os requisitos do enunciado."
        ),
    },
    "KeyError": {
        "title": "Chave Ausente em Dicionário",
        "probable_cause": (
            "Houve acesso direto a uma chave inexistente em um dicionário (d[chave])."
        ),
        "debugging_tip": (
            "Use 'chave in d', 'd.get(chave, padrao)' ou 'collections.defaultdict' ao agregar dados."
        ),
    },
    "IndexError": {
        "title": "Índice Fora dos Limites",
        "probable_cause": (
            "O código tentou acessar uma posição inexistente em lista, tupla ou array "
            "(frequentemente em entrada vazia ou limite off-by-one em laço)."
        ),
        "debugging_tip": (
            "Trate sequências vazias explicitamente e verifique os limites de 'range(...)'."
        ),
    },
    "AttributeError": {
        "title": "Atributo ou Método Inexistente",
        "probable_cause": (
            "Foi acessado um atributo/método inexistente para o tipo real do objeto "
            "(comum quando uma variável vale None ou tem estrutura diferente da esperada)."
        ),
        "debugging_tip": (
            "Confirme se o objeto foi instanciado/retornado corretamente antes de chamar o método."
        ),
    },
    "ZeroDivisionError": {
        "title": "Divisão por Zero",
        "probable_cause": (
            "Um denominador assumiu valor zero (ex.: lista vazia em cálculo de média ou "
            "amplitude max - min igual a zero na normalização)."
        ),
        "debugging_tip": (
            "Adicione guarda explícita para denominadores nulos ou amplitude zero antes da divisão."
        ),
    },
    "NotImplementedError": {
        "title": "Implementação Incompleta (NotImplementedError)",
        "probable_cause": (
            "O código ainda mantém 'raise NotImplementedError' do starter_code em pelo menos um fluxo."
        ),
        "debugging_tip": (
            "Substitua os marcadores NotImplementedError pela implementação completa dos requisitos."
        ),
    },
    "ImportError": {
        "title": "Erro de Importação",
        "probable_cause": (
            "Um símbolo ou módulo importado não existe ou tem nome diferente no ambiente científico."
        ),
        "debugging_tip": (
            "Verifique a grafia dos imports e utilize apenas bibliotecas padrão e científicas do ambiente."
        ),
    },
    "ModuleNotFoundError": {
        "title": "Módulo Não Encontrado",
        "probable_cause": (
            "O módulo especificado no 'import' não está instalado no sandbox isolado."
        ),
        "debugging_tip": (
            "Confira o nome do pacote importado e evite dependências externas fora da stack oficial."
        ),
    },
    "RecursionError": {
        "title": "Profundidade Máxima de Recursão Excedida",
        "probable_cause": (
            "Uma chamada recursiva não alcançou o caso base de parada."
        ),
        "debugging_tip": (
            "Revise a condição de parada da recursão ou prefira abordagem iterativa."
        ),
    },
    "TimeoutError": {
        "title": "Tempo Limite de Execução Excedido",
        "probable_cause": (
            "A execução ultrapassou o orçamento de tempo do sandbox por laço infinito, recursão "
            "sem término ou algoritmo com complexidade assintótica elevada."
        ),
        "debugging_tip": (
            "Verifique condições de saída em laços 'while' e substitua varreduras quadráticas por "
            "estruturas O(1)/O(n) ou operações vetorizadas."
        ),
    },
    "MemoryError": {
        "title": "Limite de Memória Excedido",
        "probable_cause": (
            "O código alocou estruturas em memória acima do limite configurado no sandbox."
        ),
        "debugging_tip": (
            "Prefira geradores/streaming em vez de materializar listas ou matrizes desnecessárias."
        ),
    },
    "SecurityViolationError": {
        "title": "Violação de Protocolo do Sandbox",
        "probable_cause": (
            "O executor isolado interrompeu a execução por falha de integridade ou violação das "
            "restrições do ambiente (rede, filesystem ou protocolo de saída)."
        ),
        "debugging_tip": (
            "Evite acessar recursos externos, alterar arquivos de sistema ou imprimir marcadores "
            "reservados de protocolo."
        ),
    },
    "EOFError": {
        "title": "Faltaram Entradas para input() (EOFError)",
        "probable_cause": (
            "Seu programa chamou input() mais vezes do que a quantidade de linhas fornecidas "
            "nos dados de entrada do teste."
        ),
        "debugging_tip": (
            "Conte quantas entradas o enunciado descreve e chame input() exatamente nessa "
            "quantidade e ordem."
        ),
    },
}

_SYNTAX_ERROR_TYPES = frozenset({"SyntaxError", "IndentationError", "TabError"})


def classify_error_category(error_type: str | None) -> tuple[str | None, str | None]:
    """Separa falhas em Erro de Sintaxe, Erro de Lógica ou Erro de Execução."""
    if not error_type or not error_type.strip():
        return (None, None)
    normalized = error_type.strip()
    if normalized in _SYNTAX_ERROR_TYPES:
        return ("syntax", "Erro de Sintaxe")
    if normalized == "AssertionError":
        return ("logic", "Erro de Lógica")
    return ("runtime", "Erro de Execução")


_BEGINNER_MINI_EXAMPLES: dict[str, dict[str, Any]] = {
    "py0_print_syntax": {
        "concept": "py0_print_syntax",
        "title": "Exemplo curto: exibindo texto e comentários",
        "code": "# Comentários começam com # e o Python os ignora\nprint(\"Linha 1 do meu programa\")\nprint(\"Valor:\", 42)",
        "line_explanations": [
            "Linha 1: começa com `#`, portanto é apenas uma anotação explicativa ignorada na execução.",
            "Linha 2: `print(...)` escreve o texto entre aspas exatamente na tela.",
            "Linha 3: separar itens por vírgula no `print()` exibe o texto seguido de um espaço e do número `42`.",
        ],
    },
    "py0_variables_assignment": {
        "concept": "py0_variables_assignment",
        "title": "Exemplo curto: criando e atualizando variáveis",
        "code": "pontos = 10\nbonus = 5\ntotal = pontos + bonus\nprint(total)",
        "line_explanations": [
            "Linha 1: guarda o número `10` com o nome (variável) `pontos` usando `=`.",
            "Linha 2: guarda o valor `5` na variável `bonus`.",
            "Linha 3: soma os valores guardados em `pontos` e `bonus` e armazena em `total`.",
            "Linha 4: mostra o conteúdo atual da variável `total` (`15`).",
        ],
    },
    "py0_primitive_types": {
        "concept": "py0_primitive_types",
        "title": "Exemplo curto: os 4 tipos básicos",
        "code": "idade = 19          # int (inteiro)\naltura = 1.72       # float (decimal com ponto)\ncurso = \"Python\"    # str (texto entre aspas)\nativo = True        # bool (True ou False)\nprint(type(altura))",
        "line_explanations": [
            "Linha 1: número sem parte decimal cria um `int`.",
            "Linha 2: número com ponto decimal cria um `float` (em Python usa-se ponto, nunca vírgula).",
            "Linha 3: texto entre aspas cria uma `str` (string).",
            "Linha 4: `True` ou `False` (com inicial maiúscula, sem aspas) cria um `bool` (booleano).",
            "Linha 5: `type(...)` mostra qual é o tipo do dado guardado.",
        ],
    },
    "py0_input_conversion": {
        "concept": "py0_input_conversion",
        "title": "Exemplo curto: lendo com input() e convertendo",
        "code": "nome = input()\nano_nasc = int(input())\nsaldo = float(input())\nprint(nome, 2026 - ano_nasc, saldo)",
        "line_explanations": [
            "Linha 1: `input()` lê uma linha digitada sempre como texto (`str`).",
            "Linha 2: `int(input())` lê o texto e o transforma em número inteiro (`int`) para poder calcular.",
            "Linha 3: `float(input())` lê o texto e o transforma em número decimal (`float`).",
            "Linha 4: exibe o nome, a diferença inteira e o saldo decimal.",
        ],
    },
    "py0_basic_arithmetic": {
        "concept": "py0_basic_arithmetic",
        "title": "Exemplo curto: quatro operações básicas",
        "code": "a = 15\nb = 4\nprint(a + b, a - b, a * b, a / b)",
        "line_explanations": [
            "Linha 1 e 2: definem dois números de exemplo (`15` e `4`).",
            "Linha 3: `+` soma (`19`), `-` subtrai (`11`), `*` multiplica (`60`) e `/` divide gerando decimal (`3.75`).",
        ],
    },
    "py0_floor_mod": {
        "concept": "py0_floor_mod",
        "title": "Exemplo curto: divisão inteira (//) e resto (%)",
        "code": "minutos = 135\nhoras = minutos // 60\nrestante = minutos % 60\nprint(horas, restante)",
        "line_explanations": [
            "Linha 1: total de minutos a converter.",
            "Linha 2: `//` devolve quantas vezes inteiras `60` cabe em `135` (`2`).",
            "Linha 3: `%` devolve o que sobra após retirar os grupos inteiros de `60` (`15`).",
            "Linha 4: imprime `2 15` (2 horas e 15 minutos).",
        ],
    },
    "py0_power_precedence": {
        "concept": "py0_power_precedence",
        "title": "Exemplo curto: potência (**) e parênteses",
        "code": "base = 3\nquadrado = base ** 2\nmedia = (7.0 + 9.0) / 2\nprint(quadrado, media)",
        "line_explanations": [
            "Linha 1: define a base `3`.",
            "Linha 2: `**` calcula a potência ($3^2 = 9$).",
            "Linha 3: os parênteses garantem que a soma aconteça antes da divisão por `2`.",
            "Linha 4: mostra `9 8.0`.",
        ],
    },
    "py0_comparison_logic": {
        "concept": "py0_comparison_logic",
        "title": "Exemplo curto: comparações e operadores lógicos",
        "code": "nota = 7.5\nfrequencia = 80\naprovado = (nota >= 7.0) and (frequencia >= 75)\nprint(aprovado)",
        "line_explanations": [
            "Linha 1 e 2: armazenam a nota e a frequência do estudante.",
            "Linha 3: `>=` compara valores retornando `True` ou `False`; `and` só resulta `True` se os dois lados forem `True`.",
            "Linha 4: imprime `True`.",
        ],
    },
    "py0_conditionals": {
        "concept": "py0_conditionals",
        "title": "Exemplo curto: decisões com if, elif e else",
        "code": "temperatura = 28\nif temperatura >= 30:\n    print(\"Quente\")\nelif temperatura >= 18:\n    print(\"Agradável\")\nelse:\n    print(\"Frio\")",
        "line_explanations": [
            "Linha 1: guarda a temperatura para testar.",
            "Linha 2 e 3: `if` verifica a primeira condição; não esqueça dos `:` ao final e dos 4 espaços antes do `print`.",
            "Linha 4 e 5: `elif` só é testado se o `if` anterior for falso.",
            "Linha 6 e 7: `else` é o caminho padrão quando nenhuma condição acima foi verdadeira.",
        ],
    },
    "py0_integrated_programs": {
        "concept": "py0_integrated_programs",
        "title": "Exemplo curto: programa completo passo a passo",
        "code": "preco = float(input())\nquantidade = int(input())\nbruto = preco * quantidade\nif quantidade >= 3:\n    total = bruto * 0.9\nelse:\n    total = bruto\nprint(f\"Total: {total:.2f}\")",
        "line_explanations": [
            "Linha 1 e 2: leem preço (decimal) e quantidade (inteiro) com conversão de tipo.",
            "Linha 3: calculam o valor bruto multiplicando preço por quantidade.",
            "Linha 4 a 7: aplicam 10% de desconto usando `if/else` quando a quantidade é 3 ou mais.",
            "Linha 8: `f\"Total: {total:.2f}\"` formata a resposta com exatamente 2 casas decimais.",
        ],
    },
}


def _inspect_beginner_code_hints(
    code: str,
    item: ExerciseDefinition,
) -> tuple[str | None, list[str]]:
    """Analisa sintaticamente código iniciante para separar erro de sintaxe de erro de lógica."""
    stripped = code.strip()
    if not stripped:
        return (
            None,
            [
                "O editor ainda está vazio. Comece escrevendo seus comandos Python abaixo dos comentários iniciais."
            ],
        )

    try:
        tree = ast.parse(code)
    except IndentationError as exc:
        lineno = exc.lineno or 1
        return (
            "syntax",
            [
                f"Erro de Sintaxe (indentação) na linha {lineno}: revise os espaços no início da linha. "
                "Dentro de blocos `if`, `elif` e `else`, use sempre 4 espaços."
            ],
        )
    except SyntaxError as exc:
        lineno = exc.lineno or 1
        raw_msg = (exc.msg or "").lower()
        if "expected ':'" in raw_msg:
            detail = "faltou colocar dois pontos `:` no final da linha (ex.: após `if ...:`)."
        elif "'=' instead of '=='" in raw_msg or "cannot assign" in raw_msg:
            detail = (
                "em comparações dentro de `if`/`elif`, use `==` (dois iguais) para comparar; "
                "`=` (um igual) serve apenas para guardar valor em variável."
            )
        elif "unterminated string" in raw_msg:
            detail = "uma aspa foi aberta mas não foi fechada no final do texto."
        elif "was never closed" in raw_msg or "closing parenthesis" in raw_msg:
            detail = "há parênteses `(` ou `)` sem o par correspondente."
        else:
            detail = exc.msg or "construção não reconhecida pelo Python."
        return ("syntax", [f"Erro de Sintaxe na linha {lineno}: {detail}"])

    hints: list[str] = []
    executable_nodes = [
        node
        for node in tree.body
        if not (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        )
    ]
    if not executable_nodes:
        hints.append(
            "Seu arquivo possui apenas comentários por enquanto. Escreva as instruções Python sem `#` no início."
        )
        return (None, hints)

    called_names: set[str] = set()
    has_arithmetic_op = False
    has_float_div = False
    has_floor_or_mod = False
    has_if = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called_names.add(node.func.id)
        elif isinstance(node, ast.BinOp):
            if isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)):
                has_arithmetic_op = True
            if isinstance(node.op, ast.Div):
                has_float_div = True
            if isinstance(node.op, (ast.FloorDiv, ast.Mod)):
                has_floor_or_mod = True
        elif isinstance(node, ast.If):
            has_if = True

    if item.execution_mode == "script" and "print" not in called_names:
        hints.append(
            "Erro de Lógica / Saída ausente: o programa não chamou `print(...)`, portanto nada aparece na saída."
        )

    if (
        "input" in called_names
        and has_arithmetic_op
        and "int" not in called_names
        and "float" not in called_names
    ):
        hints.append(
            "Atenção à conversão de tipo: `input()` sempre lê texto (`str`). Use `int(input())` ou `float(input())` antes de calcular."
        )

    if "py0_floor_mod" in item.concepts and has_float_div and not has_floor_or_mod:
        hints.append(
            "Confira os operadores: `/` faz divisão comum (com ponto decimal), enquanto `//` faz divisão inteira e `%` calcula o resto."
        )

    if "py0_conditionals" in item.concepts and not has_if:
        hints.append(
            "Este exercício exige uma estrutura de decisão usando `if` (e `elif`/`else` quando houver outros casos)."
        )

    return (None, hints)


def _find_reinforcement_exercises(
    item: ExerciseDefinition,
    loader: ContentLoader,
    progress_map: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Seleciona exercícios de reforço do mesmo assunto/unidade para consolidação."""
    bundle = loader.get_module(item.module_id)
    if bundle is None:
        return []

    target_concepts = set(item.concepts)
    candidates: list[tuple[int, int, int, ExerciseDefinition]] = []
    for ex in bundle.exercises:
        if ex.id == item.id:
            continue
        shared = len(target_concepts & set(ex.concepts))
        same_unit = 1 if (item.unit_order and ex.unit_order == item.unit_order) else 0
        prev_unit = 1 if (item.unit_order and ex.unit_order == item.unit_order - 1) else 0
        if shared == 0 and same_unit == 0:
            continue
        earlier_or_equal = 0 if ex.order <= item.order else 1
        candidates.append(
            (
                earlier_or_equal,
                -(shared * 3 + same_unit * 2 + prev_unit),
                ex.order,
                ex,
            )
        )

    candidates.sort(key=lambda row: (row[0], row[1], row[2]))
    prog = progress_map or {}
    results: list[dict[str, Any]] = []
    for _, _, _, ex in candidates[:limit]:
        ex_status = str(prog.get(ex.id, {}).get("status", "not_started"))
        results.append(
            {
                "id": ex.id,
                "title": ex.title,
                "difficulty": ex.difficulty,
                "unit": ex.unit,
                "order": ex.order,
                "status": ex_status,
                "reason": (
                    f"Pratica {ex.unit or 'o mesmo conceito'} antes de seguir adiante."
                ),
            }
        )
    return results


def _field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _resolve_error_type(sandbox_result: SandboxExecutionResult | Mapping[str, Any]) -> str:
    if bool(_field(sandbox_result, "timed_out", False)):
        return "TimeoutError"

    top_err = _field(sandbox_result, "error_type", None)
    if isinstance(top_err, str) and top_err.strip():
        return top_err.strip()

    for t in _field(sandbox_result, "test_results", []) or []:
        if not bool(_field(t, "passed", False)):
            t_err = _field(t, "error_type", None)
            if isinstance(t_err, str) and t_err.strip():
                return t_err.strip()

    stderr = str(_field(sandbox_result, "stderr", "") or "")
    for known in _ERROR_GUIDANCE:
        if known in stderr:
            return known

    return "AssertionError"


def _describe_error(error_type: str) -> dict[str, str]:
    if error_type in _ERROR_GUIDANCE:
        return {"error_type": error_type, **_ERROR_GUIDANCE[error_type]}
    return {
        "error_type": error_type,
        "title": f"Exceção {error_type}",
        "probable_cause": (
            f"Durante a execução do código ou dos testes ocorreu uma exceção do tipo '{error_type}'."
        ),
        "debugging_tip": (
            "Leia o traceback em stderr nos testes públicos para localizar a linha exata e validar "
            "as entradas que dispararam o erro."
        ),
    }


def _collect_concepts(
    item: ExerciseDefinition,
    loader: ContentLoader,
) -> list[dict[str, Any]]:
    catalog: dict[str, ConceptDefinition] = {c.id: c for c in loader.get_concepts()}
    related: list[dict[str, Any]] = []
    for concept_id in item.concepts:
        concept = catalog.get(concept_id)
        if concept is not None:
            related.append(
                {
                    "id": concept.id,
                    "name": concept.name,
                    "domain": concept.domain,
                    "description": concept.description,
                    "katex_formula": concept.katex_formula,
                }
            )
        else:
            related.append(
                {
                    "id": concept_id,
                    "name": concept_id.replace("_", " ").title(),
                    "domain": "general",
                    "description": f"Conceito associado: {concept_id}.",
                    "katex_formula": None,
                }
            )
    return related


def _recommend_lessons(
    item: ExerciseDefinition,
    loader: ContentLoader,
) -> list[dict[str, Any]]:
    bundle = loader.get_module(item.module_id)
    if bundle is None:
        return []

    target_concepts = set(item.concepts)
    matches: list[tuple[int, int, dict[str, Any]]] = []
    for lesson in bundle.module.lessons:
        overlap = [c for c in lesson.concepts if c in target_concepts]
        if overlap:
            matches.append(
                (
                    -len(overlap),
                    lesson.order,
                    {
                        "id": lesson.id,
                        "title": lesson.title,
                        "summary": lesson.summary,
                        "matching_concepts": overlap,
                    },
                )
            )
    matches.sort(key=lambda entry: (entry[0], entry[1]))
    return [entry[2] for entry in matches]


def generate_pedagogical_feedback(
    item: ExerciseDefinition,
    sandbox_result: SandboxExecutionResult | Mapping[str, Any],
    loader: ContentLoader,
    progress_before: dict[str, Any] | None = None,
    hints_unlocked: int | None = None,
    progress_map: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Gera feedback pedagógico estruturado sem nunca expor reference_solution ou hidden_tests."""
    passed = bool(_field(sandbox_result, "passed", False))
    public_passed = int(_field(sandbox_result, "public_passed", 0) or 0)
    public_total = int(_field(sandbox_result, "public_total", len(item.public_tests)) or 0)
    hidden_passed = int(_field(sandbox_result, "hidden_passed", 0) or 0)
    hidden_total = int(_field(sandbox_result, "hidden_total", len(item.hidden_tests)) or 0)
    execution_time_ms = float(_field(sandbox_result, "execution_time_ms", 0.0) or 0.0)

    total_hints = len(item.hints)
    raw_hints = (
        hints_unlocked
        if hints_unlocked is not None
        else (progress_before.get("hints_unlocked", 0) if progress_before else 0)
    )
    effective_hints = max(0, min(total_hints, int(raw_hints or 0)))

    prior_status = str(progress_before.get("status", "not_started")) if progress_before else "not_started"
    prior_failures = int(progress_before.get("failed_attempts_count", 0) or 0) if progress_before else 0

    related_concepts = _collect_concepts(item, loader)
    recommended_lessons = _recommend_lessons(item, loader)
    concept_names = ", ".join(c["name"] for c in related_concepts)
    beginner_mode = item.module_id == "mod-00-python-beginners"

    bundle = loader.get_module(item.module_id)
    unlock_min = bundle.module.completion_criteria.unlock_next_min_exercises if bundle else 7
    total_mod_ex = len(bundle.exercises) if bundle else 10

    if passed:
        if item.difficulty == "project":
            next_step = (
                f"Concluiu o projeto {item.id}! Avance no roadmap e verifique sua maestria no módulo."
            )
        elif beginner_mode:
            next_step = (
                f"Excelente passo! Siga para o próximo exercício do Módulo 0 "
                f"(meta: >={unlock_min}/{total_mod_ex} aprovados para desbloquear o Módulo 1)."
            )
        else:
            next_step = (
                f"Continue para o próximo desafio do módulo {item.module_id} "
                f"(meta: >={unlock_min}/{total_mod_ex} para desbloquear o próximo módulo)."
            )
        return {
            "status": "passed",
            "headline": f"Parabéns! '{item.title}' aprovado em todos os testes.",
            "summary": (
                f"Todos os {public_passed}/{public_total} testes públicos e "
                f"{hidden_passed}/{hidden_total} testes ocultos foram aprovados em "
                f"{execution_time_ms:.1f} ms. Conceitos consolidados: {concept_names}."
            ),
            "execution_time_ms": round(execution_time_ms, 3),
            "error_category": None,
            "error_category_label": None,
            "error_analysis": None,
            "failed_public_tests": [],
            "failed_hidden_tests_count": 0,
            "hidden_tests_total": hidden_total,
            "related_concepts": related_concepts,
            "recommended_lessons": recommended_lessons,
            "next_hint_available": False,
            "next_hint_level": None,
            "hints_unlocked": effective_hints,
            "total_hints": total_hints,
            "failures_remaining_for_solution": 0,
            "solution_unlocked": True,
            "hold_advancement": False,
            "reinforcement_exercises": [],
            "next_steps": [
                next_step,
                "Agora você já pode consultar a solução de referência para comparar linha por linha.",
            ],
        }

    # Caminho de falha: diagnóstico preciso sem vazar gabarito nem assertivas ocultas
    error_type = _resolve_error_type(sandbox_result)
    error_category, error_category_label = classify_error_category(error_type)
    error_analysis = _describe_error(error_type)

    public_hint_lookup = {t.id: t.hint_on_fail for t in item.public_tests}
    failed_public_tests: list[dict[str, Any]] = []
    failed_hidden_count = 0

    for test_res in _field(sandbox_result, "test_results", []) or []:
        if bool(_field(test_res, "passed", False)):
            continue
        if bool(_field(test_res, "is_hidden", False)):
            failed_hidden_count += 1
        else:
            test_id = str(_field(test_res, "id", ""))
            test_name = str(_field(test_res, "name", test_id))
            hint_text = _field(test_res, "hint_on_fail", None) or public_hint_lookup.get(
                test_id,
                "Revise o comportamento do seu código para este teste público.",
            )
            failed_public_tests.append(
                {
                    "id": test_id,
                    "name": test_name,
                    "error_type": _field(test_res, "error_type", None) or error_type,
                    "hint_on_fail": str(hint_text),
                }
            )

    if failed_hidden_count == 0 and hidden_total > hidden_passed:
        failed_hidden_count = hidden_total - hidden_passed

    failures_after = prior_failures + 1
    already_passed_before = prior_status == "passed"
    solution_unlocked = already_passed_before or failures_after >= SOLUTION_FAILURE_THRESHOLD
    failures_remaining = (
        0 if solution_unlocked else max(0, SOLUTION_FAILURE_THRESHOLD - failures_after)
    )
    hold_advancement = (not already_passed_before) and failures_after >= 2
    reinforcement_exercises = (
        _find_reinforcement_exercises(item, loader, progress_map)
        if hold_advancement
        else []
    )

    next_hint_available = effective_hints < total_hints
    next_hint_level = effective_hints + 1 if next_hint_available else None

    cat_prefix = f"{error_category_label}: " if error_category_label else ""
    summary_parts: list[str] = [
        f"{cat_prefix}{error_analysis['title']} ({error_type}) em {execution_time_ms:.1f} ms."
    ]
    if failed_public_tests:
        first_pub = failed_public_tests[0]
        summary_parts.append(
            f"Teste público '{first_pub['name']}' falhou: {first_pub['hint_on_fail']}"
        )
    if failed_hidden_count > 0:
        if beginner_mode:
            summary_parts.append(
                f"{failed_hidden_count} de {hidden_total} teste(s) secreto(s) não passaram — "
                "confira a grafia das mensagens, a conversão de tipos (int/float) e casos de borda."
            )
        else:
            summary_parts.append(
                f"{failed_hidden_count} de {hidden_total} teste(s) oculto(s) falharam — revise casos de borda, "
                "tipos de retorno e estabilidade numérica."
            )

    next_steps: list[str] = [error_analysis["debugging_tip"]]
    if hold_advancement and reinforcement_exercises:
        next_steps.append(
            "Como houve dificuldades recorrentes, revise primeiro os exercícios de reforço do mesmo conceito antes de avançar."
        )
    if next_hint_available and next_hint_level is not None:
        next_steps.append(
            f"Desbloqueie a dica progressiva de nível {next_hint_level}/{total_hints} para orientação direcionada."
        )
    if failures_remaining > 0:
        next_steps.append(
            f"Restam {failures_remaining} falha(s) para liberar a solução de referência (regra: 3 falhas)."
        )
    else:
        next_steps.append(
            "A solução de referência já está disponível para consulta caso queira comparar sua abordagem."
        )
    if recommended_lessons:
        lesson_titles = ", ".join(ls["title"] for ls in recommended_lessons[:2])
        next_steps.append(
            f"Revise a(s) lição(ões) recomendada(s) sobre {concept_names}: {lesson_titles}."
        )
    elif related_concepts:
        next_steps.append(f"Reforce os conceitos associados: {concept_names}.")

    return {
        "status": "failed",
        "headline": f"Submissão não aprovada ({cat_prefix}{error_analysis['title']}).",
        "summary": " ".join(summary_parts),
        "execution_time_ms": round(execution_time_ms, 3),
        "error_category": error_category,
        "error_category_label": error_category_label,
        "error_analysis": error_analysis,
        "failed_public_tests": failed_public_tests,
        "failed_hidden_tests_count": failed_hidden_count,
        "hidden_tests_total": hidden_total,
        "related_concepts": related_concepts,
        "recommended_lessons": recommended_lessons,
        "next_hint_available": next_hint_available,
        "next_hint_level": next_hint_level,
        "hints_unlocked": effective_hints,
        "total_hints": total_hints,
        "failures_remaining_for_solution": failures_remaining,
        "solution_unlocked": solution_unlocked,
        "hold_advancement": hold_advancement,
        "reinforcement_exercises": reinforcement_exercises,
        "next_steps": next_steps,
    }


_ERROR_SOCRATIC_QUESTIONS: dict[str, str] = {
    "SyntaxError": "Qual delimitador (parêntese, colchete, aspas ou ':') pode estar aberto ou mal posicionado na linha indicada?",
    "IndentationError": "Todos os blocos internos após ':' estão recuados consistentemente com 4 espaços?",
    "TabError": "Você verificou se há mistura entre tabs e espaços na indentação do trecho?",
    "NameError": "O nome exato da função ou variável está definido antes do uso e escrito exatamente como no enunciado?",
    "TypeError": "Quais são os tipos reais de cada valor envolvido na operação (por exemplo, texto str vs número int/float)?",
    "ValueError": "O valor digitado ou convertido está no formato e faixa corretos antes de usar int() ou float()?",
    "AssertionError": "Em qual caso específico (valor normal, borda, divisão ou texto impresso) a saída diverge do esperado?",
    "KeyError": "O que sua lógica deve fazer quando uma chave ainda não existe no dicionário?",
    "IndexError": "Como seu código se comporta quando a sequência está vazia ou no último elemento?",
    "AttributeError": "Alguma expressão intermediária pode estar retornando None ou um tipo diferente do esperado?",
    "ZeroDivisionError": "Como proteger o cálculo quando o denominador for igual a zero?",
    "NotImplementedError": "Qual é o passo a passo da entrada até a saída esperada para substituir o código inicial?",
    "TimeoutError": "Qual trecho está impedindo o programa de terminar dentro do limite de tempo?",
    "MemoryError": "É possível evitar criar estruturas grandes demais em memória?",
    "EOFError": "Quantos comandos input() seu programa está chamando em comparação com a quantidade de linhas descrita no problema?",
}


def _infer_tutor_error_type(error_type: str | None, stderr: str) -> str | None:
    if error_type and error_type.strip():
        return error_type.strip()
    if stderr:
        for known in _ERROR_GUIDANCE:
            if known in stderr:
                return known
    return None


def _resolve_mini_example(item: ExerciseDefinition) -> dict[str, Any] | None:
    if item.module_id != "mod-00-python-beginners":
        return None
    for concept_id in item.concepts:
        if concept_id in _BEGINNER_MINI_EXAMPLES:
            return dict(_BEGINNER_MINI_EXAMPLES[concept_id])
    return dict(_BEGINNER_MINI_EXAMPLES["py0_integrated_programs"])


def _build_ollama_socratic_prompt(
    item: ExerciseDefinition,
    related_concepts: list[dict[str, Any]],
    *,
    code: str,
    question: str,
    error_type: str | None,
    stderr: str,
    effective_hints: int,
    beginner_mode: bool = False,
    error_category_label: str | None = None,
    hold_advancement: bool = False,
) -> str:
    """Monta prompt seguro para o Ollama sem reference_solution, solution_explanation ou hidden_tests."""
    concepts_summary = "\n".join(
        f"- {c['name']} ({c['id']}): {c['description']}" for c in related_concepts
    )
    reqs_summary = "\n".join(f"- {req}" for req in item.requirements)
    public_summary = "\n".join(
        f"- {t.name}: {t.hint_on_fail}" for t in item.public_tests
    )
    unlocked_hints_summary = "\n".join(
        f"- Nível {h.level}: {h.text}"
        for h in item.hints
        if h.level <= effective_hints
    )
    safe_code = code[:6000] if code else "(nenhum código enviado)"
    safe_question = question[:2000] if question else "(sem pergunta explícita)"
    safe_stderr = stderr[:2000] if stderr else "(sem stderr)"

    persona = (
        "Você é um professor paciente de programação Python para iniciantes absolutos (Módulo 0).\n"
        "REGRAS OBRIGATÓRIAS:\n"
        "1. NUNCA forneça a solução completa nem código pronto que resolva este exercício.\n"
        "2. Escreva em português brasileiro claro e evite jargões técnicos sem explicá-los na hora.\n"
        "3. Explique o conceito antes de pedir sua aplicação, usando mini-exemplos curtos explicados linha a linha.\n"
        "4. Separe explicitamente se o problema é Erro de Sintaxe (escrita do Python) ou Erro de Lógica (cálculo/condição), explicando POR QUE o código está errado.\n"
        "5. Guie o estudante com perguntas orientadoras graduais; "
        + (
            "recomende praticar exercícios de reforço do mesmo conceito sem avançar ainda.\n"
            if hold_advancement
            else "incentive nova tentativa passo a passo.\n"
        )
        if beginner_mode
        else (
            "Você é um tutor socrático de programação científica Python (Python Research Academy).\n"
            "REGRAS OBRIGATÓRIAS:\n"
            "1. NUNCA forneça a solução completa nem código pronto que resolva o exercício.\n"
            "2. Guie o pesquisador por perguntas socráticas reflexivas e explicação conceitual clara em português.\n"
        )
    )
    json_rule = (
        "Responda EXCLUSIVAMENTE um objeto JSON válido com as chaves exatas:\n"
        '   {"socratic_questions": [str, ...], "conceptual_explanation": str, "next_step": str}\n\n'
    )

    return (
        persona
        + json_rule
        + f"Exercício: {item.title} ({item.difficulty})\n"
        + (f"Objetivo de aprendizagem: {item.learning_objective}\n" if item.learning_objective else "")
        + f"Enunciado:\n{item.statement}\n\n"
        + f"Requisitos:\n{reqs_summary}\n\n"
        + f"Conceitos associados:\n{concepts_summary}\n\n"
        + f"Testes públicos (nomes e orientações):\n{public_summary}\n\n"
        + f"Dicas já desbloqueadas pelo aluno ({effective_hints}/{len(item.hints)}):\n"
        + f"{unlocked_hints_summary or '(nenhuma dica desbloqueada)'}\n\n"
        + f"Código atual do aluno:\n```python\n{safe_code}\n```\n\n"
        + f"Categoria do erro: {error_category_label or 'Não classificada'} | Erro observado: {error_type or 'Nenhum'}\n"
        + f"Stderr:\n{safe_stderr}\n\n"
        + f"Dúvida do aluno: {safe_question}\n"
    )


def _contains_sensitive_leak(text: str, item: ExerciseDefinition) -> bool:
    """Impede que uma resposta externa reproduza gabarito ou testes ocultos literais."""
    normalized = text.strip()
    ref = item.reference_solution.strip()
    if len(ref) >= 12 and ref in normalized:
        return True
    for ht in item.hidden_tests:
        tc = ht.test_code.strip()
        if len(tc) >= 16 and tc in normalized:
            return True
    return False


def _try_ollama_socratic(
    item: ExerciseDefinition,
    related_concepts: list[dict[str, Any]],
    *,
    code: str,
    question: str,
    error_type: str | None,
    stderr: str,
    effective_hints: int,
    beginner_mode: bool = False,
    error_category: str | None = None,
    error_category_label: str | None = None,
    mini_example: dict[str, Any] | None = None,
    reinforcement_exercises: list[dict[str, Any]] | None = None,
    hold_advancement: bool = False,
) -> tuple[dict[str, Any] | None, str | None]:
    prompt = _build_ollama_socratic_prompt(
        item,
        related_concepts,
        code=code,
        question=question,
        error_type=error_type,
        stderr=stderr,
        effective_hints=effective_hints,
        beginner_mode=beginner_mode,
        error_category_label=error_category_label,
        hold_advancement=hold_advancement,
    )
    url = f"{settings.ollama_base_url.rstrip('/')}/api/generate"
    request_payload = {
        "model": settings.ollama_model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.2},
    }

    try:
        with httpx.Client(
            trust_env=False, timeout=settings.ollama_timeout_seconds
        ) as client:
            response = client.post(url, json=request_payload)
            response.raise_for_status()
            body = response.json()
    except httpx.TimeoutException:
        return None, "timeout"
    except httpx.HTTPStatusError as exc:
        return None, f"http_{exc.response.status_code}"
    except (httpx.HTTPError, ValueError) as exc:
        return None, f"unavailable:{type(exc).__name__}"

    if not isinstance(body, dict):
        return None, "invalid_ollama_response"

    raw_inner = body.get("response")
    parsed: Any
    if isinstance(raw_inner, str):
        try:
            parsed = json.loads(raw_inner)
        except json.JSONDecodeError:
            return None, "invalid_ollama_json"
    elif isinstance(raw_inner, dict):
        parsed = raw_inner
    elif "socratic_questions" in body:
        parsed = body
    else:
        return None, "empty_ollama_response"

    if not isinstance(parsed, dict):
        return None, "invalid_ollama_json"

    raw_questions = parsed.get("socratic_questions")
    explanation = str(parsed.get("conceptual_explanation") or "").strip()
    next_step = str(parsed.get("next_step") or "").strip()

    if not isinstance(raw_questions, list):
        return None, "invalid_ollama_questions"
    questions = [str(q).strip() for q in raw_questions if str(q).strip()][:5]
    if not questions or not explanation or not next_step:
        return None, "incomplete_ollama_json"

    combined_text = "\n".join([*questions, explanation, next_step])
    if _contains_sensitive_leak(combined_text, item):
        return None, "sensitive_content_filtered"

    return (
        {
            "exercise_id": item.id,
            "source": "ollama",
            "model": settings.ollama_model,
            "socratic_questions": questions,
            "conceptual_explanation": explanation,
            "next_step": next_step,
            "related_concepts": related_concepts,
            "fallback_reason": None,
            "error_category": error_category,
            "error_category_label": error_category_label,
            "beginner_mode": beginner_mode,
            "mini_example": mini_example,
            "reinforcement_exercises": list(reinforcement_exercises or []),
            "hold_advancement": hold_advancement,
        },
        None,
    )


def _build_deterministic_socratic(
    item: ExerciseDefinition,
    loader: ContentLoader,
    related_concepts: list[dict[str, Any]],
    *,
    code: str,
    question: str,
    error_type: str | None,
    stderr: str,
    effective_hints: int,
    fallback_reason: str,
    beginner_mode: bool = False,
    error_category: str | None = None,
    error_category_label: str | None = None,
    code_hints: list[str] | None = None,
    mini_example: dict[str, Any] | None = None,
    reinforcement_exercises: list[dict[str, Any]] | None = None,
    hold_advancement: bool = False,
) -> dict[str, Any]:
    inferred_error = _infer_tutor_error_type(error_type, stderr)
    questions: list[str] = []

    if inferred_error:
        err_q = _ERROR_SOCRATIC_QUESTIONS.get(
            inferred_error,
            f"O que no estado atual das variáveis levou ao erro '{inferred_error}'?",
        )
        questions.append(err_q)

    clean_question = question.strip()
    if clean_question:
        concept_label = related_concepts[0]["name"] if related_concepts else item.title
        questions.append(
            f"Sobre sua dúvida ('{clean_question[:140]}'): como a ideia de "
            f"{concept_label} ajuda a resolver o passo pedido em '{item.title}'?"
        )

    trimmed_code = code.strip()
    if not trimmed_code or "NotImplementedError" in trimmed_code:
        questions.append(_ERROR_SOCRATIC_QUESTIONS["NotImplementedError"])
    elif (
        not beginner_mode
        and "def " in trimmed_code
        and "return " not in trimmed_code
        and "yield " not in trimmed_code
    ):
        questions.append(
            "Sua função retorna explicitamente o valor computado em todos os caminhos de execução (em vez de retornar None)?"
        )

    if related_concepts:
        primary = related_concepts[0]
        if beginner_mode:
            questions.append(
                f"Pensando em '{primary['name']}', que tipo de dado (int, float, str ou bool) cada variável guarda antes da conta ou exibição?"
            )
        else:
            questions.append(
                f"Considerando '{primary['name']}', quais pré-condições e casos de borda "
                "precisam ser garantidos antes do cálculo principal?"
            )

    if item.requirements:
        if beginner_mode:
            questions.append(
                f"Conferindo o primeiro requisito ('{item.requirements[0]}'): se você rodar seu código linha por linha com valores de exemplo, a saída fica exatamente igual ao esperado?"
            )
        else:
            questions.append(
                f"Ao testar mentalmente sua lógica contra o requisito '{item.requirements[0]}', "
                "cada passo intermediário produz o tipo e formato esperados?"
            )

    deduped_questions = list(dict.fromkeys(questions))[:4]

    explanation_parts: list[str] = []
    if inferred_error:
        err_info = _describe_error(inferred_error)
        cat_label = error_category_label or "Diagnóstico"
        explanation_parts.append(
            f"**{cat_label} ({err_info['title']})**: {err_info['probable_cause']}"
        )
    if code_hints:
        explanation_parts.extend(code_hints)
    if related_concepts:
        concept_summaries = "; ".join(
            f"**{c['name']}**: {c['description']}" for c in related_concepts[:2]
        )
        explanation_parts.append(
            ("Conceito explicado — " if beginner_mode else "Base conceitual relevante — ")
            + concept_summaries
        )
    if clean_question:
        explanation_parts.append(
            "Dica para sua dúvida: teste seu raciocínio com um caso bem simples de entrada antes de generalizar."
            if beginner_mode
            else "Em relação à sua pergunta, decomponha o problema nos requisitos públicos antes de otimizar."
        )
    if not explanation_parts:
        explanation_parts.append(
            f"Foque nos requisitos principais de '{item.title}' e execute uma linha de cada vez mentalmente com um exemplo pequeno."
        )

    recommended_lessons = _recommend_lessons(item, loader)
    total_hints = len(item.hints)
    next_steps: list[str] = []
    if inferred_error:
        next_steps.append(_describe_error(inferred_error)["debugging_tip"])
    if hold_advancement and reinforcement_exercises:
        next_steps.append(
            "Como houve dificuldades seguidas neste tópico, pratique primeiro um exercício de reforço recomendado abaixo antes de avançar."
        )
    if effective_hints < total_hints:
        next_steps.append(
            f"Clique em Testar Públicos e, se precisar, desbloqueie a Dica {effective_hints + 1}/{total_hints}."
        )
    else:
        next_steps.append(
            "Revise as 3 dicas desbloqueadas e compare com o exemplo curto linha a linha."
            if beginner_mode
            else "Revise as 3 dicas já desbloqueadas e valide cada teste público isoladamente."
        )
    if recommended_lessons:
        next_steps.append(
            f"Consulte a lição '{recommended_lessons[0]['title']}' para revisar o assunto passo a passo."
        )

    return {
        "exercise_id": item.id,
        "source": "deterministic",
        "model": "deterministic-offline",
        "socratic_questions": deduped_questions,
        "conceptual_explanation": " ".join(explanation_parts),
        "next_step": " ".join(next_steps),
        "related_concepts": related_concepts,
        "fallback_reason": fallback_reason,
        "error_category": error_category,
        "error_category_label": error_category_label,
        "beginner_mode": beginner_mode,
        "mini_example": mini_example,
        "reinforcement_exercises": list(reinforcement_exercises or []),
        "hold_advancement": hold_advancement,
    }


def generate_socratic_guidance(
    item: ExerciseDefinition,
    loader: ContentLoader,
    *,
    code: str = "",
    question: str = "",
    error_type: str | None = None,
    stderr: str = "",
    hints_unlocked: int = 0,
    progress: dict[str, Any] | None = None,
    progress_map: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Gera orientação socrática híbrida (Ollama local opcional ou motor determinístico offline)."""
    total_hints = len(item.hints)
    raw_hints = (
        hints_unlocked
        if hints_unlocked
        else (progress.get("hints_unlocked", 0) if progress else 0)
    )
    effective_hints = max(0, min(total_hints, int(raw_hints or 0)))
    related_concepts = _collect_concepts(item, loader)
    inferred_error = _infer_tutor_error_type(error_type, stderr)

    beginner_mode = item.module_id == "mod-00-python-beginners"
    code_hints: list[str] = []
    detected_cat: str | None = None
    if beginner_mode and code.strip():
        detected_cat, code_hints = _inspect_beginner_code_hints(code, item)
        if detected_cat == "syntax" and not inferred_error:
            inferred_error = "SyntaxError"

    error_category, error_category_label = classify_error_category(inferred_error)
    failures_cnt = int((progress or {}).get("failed_attempts_count", 0) or 0)
    current_status = str((progress or {}).get("status", "not_started"))
    hold_advancement = bool(current_status != "passed" and failures_cnt >= 2)
    mini_example = _resolve_mini_example(item) if beginner_mode else None
    reinforcement_exercises = (
        _find_reinforcement_exercises(item, loader, progress_map)
        if (beginner_mode or hold_advancement)
        else []
    )

    fallback_reason = "disabled"
    if settings.ollama_enabled:
        ollama_result, err_reason = _try_ollama_socratic(
            item,
            related_concepts,
            code=code,
            question=question,
            error_type=inferred_error,
            stderr=stderr,
            effective_hints=effective_hints,
            beginner_mode=beginner_mode,
            error_category=error_category,
            error_category_label=error_category_label,
            mini_example=mini_example,
            reinforcement_exercises=reinforcement_exercises,
            hold_advancement=hold_advancement,
        )
        if ollama_result is not None:
            return ollama_result
        fallback_reason = err_reason or "ollama_fallback"

    return _build_deterministic_socratic(
        item,
        loader,
        related_concepts,
        code=code,
        question=question,
        error_type=inferred_error,
        stderr=stderr,
        effective_hints=effective_hints,
        fallback_reason=fallback_reason,
        beginner_mode=beginner_mode,
        error_category=error_category,
        error_category_label=error_category_label,
        code_hints=code_hints,
        mini_example=mini_example,
        reinforcement_exercises=reinforcement_exercises,
        hold_advancement=hold_advancement,
    )
