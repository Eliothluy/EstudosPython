"""Orientador pedagógico para análise de submissões sem exposição de gabarito."""

from __future__ import annotations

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
}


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

    if passed:
        next_step = (
            f"Concluiu o projeto {item.id}! Avance no roadmap e verifique sua maestria no módulo."
            if item.difficulty == "project"
            else f"Continue para o próximo desafio do módulo {item.module_id} (meta: >=7/10 para desbloquear o próximo módulo)."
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
            "next_steps": [
                next_step,
                "Agora você já pode consultar a solução de referência para comparar complexidade e estilo.",
            ],
        }

    # Caminho de falha: diagnóstico preciso sem vazar gabarito nem assertivas ocultas
    error_type = _resolve_error_type(sandbox_result)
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
                "Revise o comportamento da função para este caso público.",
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

    next_hint_available = effective_hints < total_hints
    next_hint_level = effective_hints + 1 if next_hint_available else None

    summary_parts: list[str] = [
        f"Detectado {error_analysis['title']} ({error_type}) em {execution_time_ms:.1f} ms."
    ]
    if failed_public_tests:
        first_pub = failed_public_tests[0]
        summary_parts.append(
            f"Teste público '{first_pub['name']}' falhou: {first_pub['hint_on_fail']}"
        )
    if failed_hidden_count > 0:
        summary_parts.append(
            f"{failed_hidden_count} de {hidden_total} teste(s) oculto(s) falharam — revise casos de borda, "
            "tipos de retorno e estabilidade numérica."
        )

    next_steps: list[str] = [error_analysis["debugging_tip"]]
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
        "headline": f"Submissão não aprovada ({error_analysis['title']}).",
        "summary": " ".join(summary_parts),
        "execution_time_ms": round(execution_time_ms, 3),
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
        "next_steps": next_steps,
    }


_ERROR_SOCRATIC_QUESTIONS: dict[str, str] = {
    "SyntaxError": "Qual delimitador (parêntese, colchete, aspas ou ':') pode estar aberto ou mal posicionado na linha indicada?",
    "IndentationError": "Todos os blocos internos após ':' estão recuados consistentemente com 4 espaços?",
    "TabError": "Você verificou se há mistura entre tabs e espaços na indentação do trecho?",
    "NameError": "O nome exato da função, classe ou variável está definido antes do uso e alinhado com o enunciado?",
    "TypeError": "Quais são os tipos reais de cada argumento e do retorno da função antes da operação que falhou?",
    "ValueError": "Qual validação de domínio ou dimensão precisa ocorrer antes de converter ou processar a entrada?",
    "AssertionError": "Em qual caso específico (entrada vazia, caso unitário, sinal ou precisão) sua saída diverge do contrato?",
    "KeyError": "O que sua lógica deve fazer quando uma chave ainda não existe no dicionário?",
    "IndexError": "Como seu código se comporta quando a sequência está vazia ou no último elemento do laço?",
    "AttributeError": "Alguma expressão intermediária pode estar retornando None ou um tipo diferente do esperado?",
    "ZeroDivisionError": "Como proteger o cálculo quando o denominador ou a amplitude (max - min) for igual a zero?",
    "NotImplementedError": "Qual é o fluxo passo a passo da entrada até o retorno esperado para substituir o marcador NotImplementedError?",
    "TimeoutError": "Qual laço ou complexidade assintótica está impedindo o término dentro do orçamento de tempo?",
    "MemoryError": "É possível processar os dados em streaming/blocos ou evitar cópias intermediárias grandes em memória?",
}


def _infer_tutor_error_type(error_type: str | None, stderr: str) -> str | None:
    if error_type and error_type.strip():
        return error_type.strip()
    if stderr:
        for known in _ERROR_GUIDANCE:
            if known in stderr:
                return known
    return None


def _build_ollama_socratic_prompt(
    item: ExerciseDefinition,
    related_concepts: list[dict[str, Any]],
    *,
    code: str,
    question: str,
    error_type: str | None,
    stderr: str,
    effective_hints: int,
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

    return (
        "Você é um tutor socrático de programação científica Python (Python Research Academy).\n"
        "REGRAS OBRIGATÓRIAS:\n"
        "1. NUNCA forneça a solução completa nem código pronto que resolva o exercício.\n"
        "2. Guie o pesquisador por perguntas socráticas reflexivas e explicação conceitual clara em português.\n"
        "3. Responda EXCLUSIVAMENTE um objeto JSON válido com as chaves exatas:\n"
        '   {"socratic_questions": [str, ...], "conceptual_explanation": str, "next_step": str}\n\n'
        f"Exercício: {item.title} ({item.difficulty})\n"
        f"Enunciado:\n{item.statement}\n\n"
        f"Requisitos:\n{reqs_summary}\n\n"
        f"Conceitos associados:\n{concepts_summary}\n\n"
        f"Testes públicos (nomes e orientações):\n{public_summary}\n\n"
        f"Dicas já desbloqueadas pelo aluno ({effective_hints}/{len(item.hints)}):\n"
        f"{unlocked_hints_summary or '(nenhuma dica desbloqueada)'}\n\n"
        f"Código atual do aluno:\n```python\n{safe_code}\n```\n\n"
        f"Erro observado: {error_type or 'Nenhum'}\n"
        f"Stderr:\n{safe_stderr}\n\n"
        f"Dúvida do aluno: {safe_question}\n"
    )


def _contains_sensitive_leak(text: str, item: ExerciseDefinition) -> bool:
    """Impede que uma resposta externa reproduza gabarito ou testes ocultos literais."""
    normalized = text.strip()
    ref = item.reference_solution.strip()
    if len(ref) >= 24 and ref in normalized:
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
) -> tuple[dict[str, Any] | None, str | None]:
    prompt = _build_ollama_socratic_prompt(
        item,
        related_concepts,
        code=code,
        question=question,
        error_type=error_type,
        stderr=stderr,
        effective_hints=effective_hints,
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
) -> dict[str, Any]:
    inferred_error = _infer_tutor_error_type(error_type, stderr)
    questions: list[str] = []

    if inferred_error:
        err_q = _ERROR_SOCRATIC_QUESTIONS.get(
            inferred_error,
            f"O que no estado atual das variáveis levou à exceção '{inferred_error}'?",
        )
        questions.append(err_q)

    clean_question = question.strip()
    if clean_question:
        concept_label = related_concepts[0]["name"] if related_concepts else item.title
        questions.append(
            f"Sobre sua dúvida ('{clean_question[:140]}'): como o conceito de "
            f"{concept_label} se conecta diretamente aos requisitos de '{item.title}'?"
        )

    trimmed_code = code.strip()
    if not trimmed_code or "NotImplementedError" in trimmed_code:
        questions.append(_ERROR_SOCRATIC_QUESTIONS["NotImplementedError"])
    elif "def " in trimmed_code and "return " not in trimmed_code and "yield " not in trimmed_code:
        questions.append(
            "Sua função retorna explicitamente o valor computado em todos os caminhos de execução (em vez de retornar None)?"
        )

    if related_concepts:
        primary = related_concepts[0]
        questions.append(
            f"Considerando '{primary['name']}', quais pré-condições e casos de borda "
            "precisam ser garantidos antes do cálculo principal?"
        )

    if item.requirements:
        questions.append(
            f"Ao testar mentalmente sua lógica contra o requisito '{item.requirements[0]}', "
            "cada passo intermediário produz o tipo e formato esperados?"
        )

    # Remove duplicatas mantendo ordem e limite razoável
    deduped_questions = list(dict.fromkeys(questions))[:4]

    explanation_parts: list[str] = []
    if inferred_error:
        err_info = _describe_error(inferred_error)
        explanation_parts.append(
            f"Diagnóstico ({err_info['title']}): {err_info['probable_cause']}"
        )
    if related_concepts:
        concept_summaries = "; ".join(
            f"{c['name']}: {c['description']}" for c in related_concepts[:2]
        )
        explanation_parts.append(f"Base conceitual relevante — {concept_summaries}")
    if clean_question:
        explanation_parts.append(
            "Em relação à sua pergunta, decomponha o problema nos requisitos públicos antes de otimizar."
        )
    if not explanation_parts:
        explanation_parts.append(
            f"Foque nos requisitos principais de '{item.title}' e valide entradas pequenas passo a passo."
        )

    recommended_lessons = _recommend_lessons(item, loader)
    total_hints = len(item.hints)
    next_steps: list[str] = []
    if inferred_error:
        next_steps.append(_describe_error(inferred_error)["debugging_tip"])
    if effective_hints < total_hints:
        next_steps.append(
            f"Execute os testes públicos e, se precisar de mais direcionamento, desbloqueie a dica {effective_hints + 1}/{total_hints}."
        )
    else:
        next_steps.append(
            "Revise as 3 dicas já desbloqueadas e valide cada teste público isoladamente."
        )
    if recommended_lessons:
        next_steps.append(
            f"Consulte a lição '{recommended_lessons[0]['title']}' para reforçar o conceito."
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
    )
