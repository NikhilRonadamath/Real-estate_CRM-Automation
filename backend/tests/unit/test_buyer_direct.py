"""Direct verification script - runs without pytest/faker dependency."""
import sys
sys.path.insert(0, "C:/Users/nikhil.ronadamath/OneDrive - Accenture/Desktop/Real-estate_CRM Automation/backend")

from app.ai.buyer_intent import detect_buyer_intent
from app.ai.buyer_conversation_agent import _extract_preferences_keyword_fallback
from app.models.buyer_preference import BuyerPreference

passed = 0
failed = 0

def check(condition, msg):
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS: {msg}")
    else:
        failed += 1
        print(f"  FAIL: {msg}")

# Test 1: Intent detection - buying message
print("Test 1: Buying message detected")
is_buyer, conf = detect_buyer_intent("Hi, I am looking to buy a property. Can you help me find one?")
check(is_buyer is True, f"is_buyer=True (got {is_buyer})")
check(conf > 0, f"confidence > 0 (got {conf:.2f})")

# Test 2: Location-only NOT detected as new buyer
print("Test 2: Location-only not detected as new buyer")
is_buyer, conf = detect_buyer_intent("Bangalore Bellandur area")
check(is_buyer is False, f"is_buyer=False (got {is_buyer})")
check(conf < 0.5, f"confidence < 0.5 (got {conf:.2f})")

# Test 3: Keyword fallback - Bangalore Bellandur area
print("Test 3: Fallback - Bangalore Bellandur area")
result = _extract_preferences_keyword_fallback("Bangalore Bellandur area")
check("preferred_location" in result, "preferred_location extracted")
check("Bangalore" in result.get("preferred_location", ""), "Bangalore in location")
check("Bellandur" in result.get("preferred_location", ""), "Bellandur in location")

# Test 4: Keyword fallback - Near Whitefield
print("Test 4: Fallback - Near Whitefield")
result = _extract_preferences_keyword_fallback("Near Whitefield")
check("preferred_location" in result, "preferred_location extracted")
check("Whitefield" in result.get("preferred_location", ""), "Whitefield in location")

# Test 5: Keyword fallback - Sarjapur Road
print("Test 5: Fallback - Sarjapur Road")
result = _extract_preferences_keyword_fallback("Sarjapur Road")
check("preferred_location" in result, "preferred_location extracted")
check("Sarjapur" in result.get("preferred_location", ""), "Sarjapur in location")

# Test 6: Keyword fallback - 2BHK
print("Test 6: Fallback - 2BHK flat")
result = _extract_preferences_keyword_fallback("I need a 2BHK flat")
check(result.get("property_type") == "2BHK", f"property_type=2BHK (got {result.get('property_type')})")

# Test 7: Keyword fallback - under 80 lakhs
print("Test 7: Fallback - under 80 lakhs")
result = _extract_preferences_keyword_fallback("under 80 lakhs")
check(result.get("budget_max") == 80.0, f"budget_max=80.0 (got {result.get('budget_max')})")

# Test 8: Keyword fallback - ready to move
print("Test 8: Fallback - ready to move")
result = _extract_preferences_keyword_fallback("ready to move 2BHK in Whitefield")
check(result.get("possession_preference") == "ready-to-move", f"possession=ready-to-move (got {result.get('possession_preference')})")

# Test 9: Empty message returns empty
print("Test 9: Empty message")
result = _extract_preferences_keyword_fallback("")
check(result == {}, f"empty dict (got {result})")

# Test 10: Non-buyer message
print("Test 10: Non-buyer greeting")
is_buyer, _ = detect_buyer_intent("Hello, how are you?")
check(is_buyer is False, f"is_buyer=False (got {is_buyer})")

print(f"\n{'='*40}")
print(f"Results: {passed} passed, {failed} failed out of {passed + failed} tests")
if failed == 0:
    print("ALL TESTS PASSED!")
else:
    print("SOME TESTS FAILED!")
    sys.exit(1)