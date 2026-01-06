"""
Test script to verify Groq API key is working
"""
from config import Config
from utils import generate_ai_summary, answer_question

def test_groq_api():
    """Test if Groq API is working"""
    print("Testing Groq API Configuration...")
    print("=" * 50)
    
    # Check if API key is set
    if not Config.GROQ_API_KEY:
        print("ERROR: GROQ_API_KEY is not set in .env file")
        return False
    
    print(f"[OK] API Key found (length: {len(Config.GROQ_API_KEY)})")
    print(f"[OK] API Key starts with: {Config.GROQ_API_KEY[:10]}...")
    
    # Test with a simple summary
    print("\nTesting AI Summary Generation...")
    test_content = """
    Meeting Notes - Project Kickoff
    
    Date: November 12, 2025
    Attendees: John, Sarah, Mike
    
    Discussion:
    - Project timeline needs to be finalized
    - Budget approval pending
    - Team needs to complete onboarding
    
    Action Items:
    - John will finalize timeline by Friday
    - Sarah will follow up on budget approval
    - Mike will schedule onboarding sessions
    """
    
    try:
        summary, action_items = generate_ai_summary(test_content)
        
        if summary and not summary.startswith("Error"):
            print("[OK] AI Summary generation: SUCCESS")
            print(f"\nSummary preview: {summary[:100]}...")
            print(f"\nAction items found: {len(action_items)}")
            if action_items:
                for i, item in enumerate(action_items[:3], 1):
                    print(f"  {i}. {item}")
            return True
        else:
            print(f"[ERROR] AI Summary generation: FAILED")
            print(f"Error: {summary}")
            return False
            
    except Exception as e:
        print(f"[ERROR] Error testing API: {str(e)}")
        return False

if __name__ == '__main__':
    success = test_groq_api()
    print("\n" + "=" * 50)
    if success:
        print("[OK] Groq API is configured and working correctly!")
    else:
        print("[ERROR] Groq API configuration needs attention")
        print("\nTroubleshooting:")
        print("1. Verify your API key is correct in .env file")
        print("2. Check your Groq account has available credits")
        print("3. Ensure you have internet connection")

