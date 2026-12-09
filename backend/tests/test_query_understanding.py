from app.rag.retrieval.identifiers import infer_identifier_type, normalize_identifier
from app.rag.retrieval.query_understanding import QueryUnderstandingService


def test_exact_identifier_lookup_preserves_leading_zeros_and_extracts_attribute():
    service = QueryUnderstandingService()
    analysis = service.analyze("Find the hall number for roll number 002303737824721092")

    assert analysis.intent == "exact_identifier"
    assert analysis.recommended_mode == "exact_identifier"
    assert analysis.extracted_identifiers
    assert analysis.extracted_identifiers[0].raw_value == "002303737824721092"
    assert analysis.extracted_identifiers[0].normalized_value == "002303737824721092"
    assert analysis.extracted_identifiers[0].identifier_type == "roll_number"
    assert analysis.target_attribute == "hall number"
    assert analysis.original_query == "Find the hall number for roll number 002303737824721092"


def test_alphanumeric_document_id_and_registration_number_detection():
    service = QueryUnderstandingService()
    doc_analysis = service.analyze("Find document ID ABC123")
    reg_analysis = service.analyze("Which hall is assigned to registration number 123456789?")

    assert doc_analysis.intent == "exact_identifier"
    assert [item.raw_value for item in doc_analysis.extracted_identifiers] == ["ABC123"]
    assert doc_analysis.extracted_identifiers[0].identifier_type == "document_id"

    assert reg_analysis.intent == "exact_identifier"
    assert [item.raw_value for item in reg_analysis.extracted_identifiers] == ["123456789"]
    assert reg_analysis.extracted_identifiers[0].identifier_type == "registration_number"
    assert reg_analysis.target_attribute == "hall number"


def test_document_inventory_queries_route_to_metadata():
    service = QueryUnderstandingService()

    list_all = service.analyze("List all my uploaded documents.")
    tamil_count = service.analyze("How many Tamil documents do I have?")
    pdf_filter = service.analyze("Show all PDFs related to interviews.")

    assert list_all.intent == "metadata"
    assert list_all.recommended_mode == "metadata"
    assert list_all.metadata_query is not None
    assert list_all.metadata_query.action == "list"

    assert tamil_count.intent == "metadata"
    assert tamil_count.metadata_query is not None
    assert tamil_count.metadata_query.action == "count"
    assert tamil_count.metadata_query.language == "ta"

    assert pdf_filter.intent == "metadata"
    assert pdf_filter.metadata_query is not None
    assert pdf_filter.metadata_query.mime_type == "application/pdf"
    assert "interview" in (pdf_filter.metadata_query.filename_query or "").casefold()


def test_exact_keyword_search_routes_to_keyword_or_hybrid():
    service = QueryUnderstandingService()
    analysis = service.analyze(
        "Find every occurrence of PostgreSQL.",
        configured_mode="hybrid",
    )

    assert analysis.intent == "keyword"
    assert analysis.recommended_mode == "keyword_only"
    assert "PostgreSQL" in analysis.keywords


def test_semantic_questions_route_to_semantic_or_hybrid():
    service = QueryUnderstandingService()
    hybrid_analysis = service.analyze(
        "Explain the limitations of my research paper.",
        configured_mode="hybrid",
    )
    semantic_only_analysis = service.analyze(
        "Tell me about myself using my resume.",
        configured_mode="semantic_only",
    )

    assert hybrid_analysis.intent == "semantic"
    assert hybrid_analysis.recommended_mode == "hybrid"
    assert semantic_only_analysis.intent == "semantic"
    assert semantic_only_analysis.recommended_mode == "semantic_only"


def test_conversational_followup_resolves_references_without_altering_original_query():
    service = QueryUnderstandingService()
    history = [
        {"role": "user", "content": "Explain the Accenture interview paper."},
        {"role": "assistant", "content": "It covers coding and system design rounds."},
    ]
    analysis = service.analyze("What about its dataset?", history=history)

    assert analysis.depends_on_history is True
    assert analysis.original_query == "What about its dataset?"
    assert analysis.resolved_query != analysis.original_query
    assert "Accenture" in analysis.resolved_query


def test_identifier_normalization_preserves_leading_zeros():
    assert normalize_identifier(" 00-123 456 ") == "00123456"
    assert normalize_identifier("abc-123") == "ABC123"
    assert infer_identifier_type("hall ticket number 99887766", "99887766") == "hall_ticket"
