"""Debug script for buyer intent detection."# Debug file - removed after troubleshooting
sys.path.insert(0, "C:/Users/nikhil.ronadamath/OneDrive - Accenture/Desktop/Real-estate_CRM Automation/backend")

# Force reimport by removing cached modules
for mod in list(sys.modules.keys()):
    if mod.startswith("app."):
        del sys.modules[mod]

from app.ai.buyer_intent import _score_message, detect_buyer_intent, BUYING_INTENT_KEYWORDS, PROPERTY_TYPE_KEYWORDS, LOCATION_KEYWORDS, BUDGET_KEYWORDS, BUYER_INTENT_THRESHOLD

msg = "bangalore bellandur area"
score = _score_message(msg)
print(f"Message: '{msg}'")
print(f"Score: {score}")
print(f"Threshold: {BUYER_INTENT_THRESHOLD}")
print(f"is_buyer: {score >= BUYER_INTENT_THRESHOLD}")
print(f"confidence: {min(score / 5.0, 1.0)}")

print("\nMatching keywords:")
for kw in BUYING_INTENT_KEYWORDS:
    if kw in msg:
        print(f"  BUYING: '{kw}'")
for kw in PROPERTY_TYPE_KEYWORDS:
    if kw in msg:
        print(f"  PROPERTY: '{kw}'")
for kw in LOCATION_KEYWORDS:
    if kw in msg:
        print(f"  LOCATION: '{kw}'")
for kw in BUDGET_KEYWORDS:
    if kw in msg:
        print(f"  BUDGET: '{kw}'")

is_buyer, conf = detect_buyer_intent("Bangalore Bellandur area")
print(f"\ndetect_buyer_intent result: is_buyer={is_buyer}, confidence={conf:.2f}")