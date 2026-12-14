import pytest

PIPELINE_ENDPOINTS = [
    ("/pipeline/run", "post"),
    ("/pipeline/status", "get"),
    ("/pipeline/history", "get"),
    ("/pipeline/history/{run_id}", "get"),
    ("/pipeline/rejected-records", "get"),
]

@pytest.fixture
def spec(client):
    return client.get("/openapi.json").json()


def success_schema(operation):
    codes = sorted(code for code in operation["responses"] if code.startswith("2"))
    return operation["responses"][codes[0]]["content"]["application/json"]["schema"]

def schema_name(schema):
    ref = schema["$ref"] if "$ref" in schema else schema["items"]["$ref"]
    return ref.split("/")[-1]

def test_pipeline_endpoints_show_the_api_key_in_swagger(spec):
    schemes = spec["components"]["securitySchemes"].values()
    assert any(item["type"] == "apiKey" and item["in"] == "header" and item["name"] == "X-API-Key" for item in schemes)
    for path, method in PIPELINE_ENDPOINTS:
        assert spec["paths"][path][method]["security"]


def test_data_endpoints_are_not_marked_as_secured(spec):
    for path in ["/products", "/customers", "/carts", "/analytics/summary", "/health"]:
        assert "security" not in spec["paths"][path]["get"]


def test_every_endpoint_documents_its_answer_with_a_named_model(spec):
    for path, methods in spec["paths"].items():
        for method, operation in methods.items():
            schema = success_schema(operation)
            assert "$ref" in schema or "$ref" in schema.get("items", {}), (method, path)

def test_error_answers_are_documented(spec):
    paths = spec["paths"]
    assert "401" in paths["/pipeline/run"]["post"]["responses"]
    assert "409" in paths["/pipeline/run"]["post"]["responses"]
    assert "401" in paths["/pipeline/status"]["get"]["responses"]
    assert "404" in paths["/pipeline/history/{run_id}"]["get"]["responses"]
    assert "404" in paths["/products/{product_id}"]["get"]["responses"]
    assert "404" in paths["/customers/{customer_id}"]["get"]["responses"]
    assert "404" in paths["/carts/{cart_id}"]["get"]["responses"]

def test_money_fields_are_documented_as_numbers(spec):
    operation = spec["paths"]["/products/{product_id}"]["get"]
    name = schema_name(success_schema(operation))
    properties = spec["components"]["schemas"][name]["properties"]
    assert properties["price"]["type"] == "number"
    assert properties["stock"]["type"] == "integer"