import json
from decimal import Decimal

from django.conf import settings
from django.db.models import DecimalField, ExpressionWrapper, F, Value
from Hebergement.models import HebergementChambre
from openai import OpenAI
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

# Only public catalogue searches are permitted; no model or field names from the LLM.
SORTS = {"price_asc": "public_price", "price_desc": "-public_price", "name": "nom_chambre"}

def parse_search(raw):
    if not isinstance(raw, str) or len(raw) > 4096:
        raise ValueError("Invalid search")
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) - {"city", "hotel", "sort", "limit"}:
        raise ValueError("Unsupported search")
    for key in ("city", "hotel"):
        if key in data and (not isinstance(data[key], str) or len(data[key]) > 100):
            raise ValueError("Invalid filter")
    sort = data.get("sort", "name")
    limit = data.get("limit", 10)
    if not isinstance(sort, str) or sort not in SORTS or type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Invalid sort or limit")
    return data

def execute_and_display_query(raw):
    data = parse_search(raw)
    rooms = HebergementChambre.objects.filter(
        hebergement__autorisation=True, hebergement__delete=False,
        disponible_chambre__gt=0,
    ).annotate(public_price=ExpressionWrapper(
        F("prix_nuit_chambre") * (Value(Decimal("1")) + F("hebergement__taux_commission") / Value(Decimal("100"))),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    ))
    if data.get("city"):
        rooms = rooms.filter(hebergement__localisation__ville__icontains=data["city"])
    if data.get("hotel"):
        rooms = rooms.filter(hebergement__nom_hebergement__icontains=data["hotel"])
    rows = rooms.order_by(SORTS[data.get("sort", "name")], "pk").values(
        "nom_chambre", "hebergement__nom_hebergement", "hebergement__localisation__ville",
        "capacite", "public_price",
    )[:data.get("limit", 10)]
    return list(rows)

def get_data_by_request(question):
    if not isinstance(question, str) or not question.strip() or len(question) > 2000:
        return {"error": "Invalid question"}
    try:
        client = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=15, max_retries=0)
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": "Convert the request to a JSON object for a public room catalogue search only. Optional keys: city (string), hotel (string), sort (price_asc, price_desc, name), limit (integer 1-20). Never return code, SQL, other fields, or private data. For unsupported questions return an object with an unsupported key so it is rejected."},
                {"role": "user", "content": question},
            ],
            temperature=0, max_tokens=200,
        )
        return execute_and_display_query(response.choices[0].message.content)
    except Exception:
        return {"error": "Search unavailable or unsupported"}

@api_view(["POST"])
@permission_classes([AllowAny])
def test_database(request):
    question = "Quelle est la chambre la plus chère du site ?"
    return Response({"response": get_data_by_request(question)})
