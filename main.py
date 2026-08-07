import os
import time
import json
import random
import requests
from google import genai
from google.genai import errors

# =====================================================================
# CONFIGURATION
# Fill in your API keys, Page details, and Affiliate links below.
# =====================================================================
CONFIG = {
    "GEMINI_API_KEY": "",
    "X_BEARER_TOKEN": "AQ.Ab8RN6IaOLS6YnY6m66Q-XDkgNT8sADgVSY5PiGth63b6EemsA", 
    "FB_PAGE_ID": "",
    "FB_PAGE_TOKEN": "",
    "MY_SHOPEE_LINK": "https://shope.ee/your_affiliate_link"
}

DB_FILE = "processed_tweets.json"


def load_processed_tweets():
    """Loads already processed tweet IDs to avoid duplicate posts."""
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception as e:
            print(f"[ERROR] Failed to load processed tweets: {e}")
    return set()


def save_processed_tweets(processed_set):
    """Saves processed tweet IDs back to JSON database."""
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(list(processed_set), f, ensure_ascii=False, indent=4)
    except Exception as e:
        print(f"[ERROR] Failed to save processed tweets: {e}")


def scan_tweets(processed_ids):
    """
    Scans recent Thai tweets containing keywords 'พิกัด' or 'ป้ายยา'.
    Filters for tweets that have more than 100 likes and haven't been processed.
    """
    if not CONFIG["X_BEARER_TOKEN"]:
        print("[WARN] X_BEARER_TOKEN is not configured. Skipping tweet scan.")
        return []

    url = "https://api.twitter.com/2/tweets/search/recent"
    headers = {
        "Authorization": f"Bearer {CONFIG['X_BEARER_TOKEN']}"
    }
    params = {
        "query": "(พิกัด OR ป้ายยา) lang:th -is:retweet",
        "tweet.fields": "public_metrics,created_at",
        "max_results": 10
    }

    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        if response.status_code == 200:
            tweets_data = response.json().get("data", [])
            eligible_tweets = []
            for tweet in tweets_data:
                tweet_id = tweet.get("id")
                if tweet_id in processed_ids:
                    continue

                metrics = tweet.get("public_metrics", {})
                like_count = metrics.get("like_count", 0)

                # Filter condition: like_count > 100
                if like_count > 100:
                    eligible_tweets.append(tweet)
            return eligible_tweets
        else:
            print(f"[ERROR] X API returned status code {response.status_code}: {response.text}")
    except Exception as e:
        print(f"[ERROR] Exception occurred during scanning tweets: {e}")
    return []


def generate_caption(tweet_text):
    """
    Uses modern google-genai client with gemini-2.5-flash
    to extract products and write trendy teenage Thai marketing captions.
    """
    if not CONFIG["GEMINI_API_KEY"]:
        print("[WARN] GEMINI_API_KEY is not configured. Skipping Gemini generation.")
        return None

    try:
        # Initializing client via the new official SDK
        client = genai.Client(api_key=CONFIG["GEMINI_API_KEY"])

        prompt = f"""You are an expert affiliate marketer.
Analyze this Thai tweet: "{tweet_text}"
Extract the product being referred to.
Write a trendy, cool, teenage-style Thai caption recommending/promoting this product.

Strict Rules:
1. The caption must be persuasive and engaging in Thai teenage slang (วัยรุ่นๆ เช่น ป้ายยาเลย, ของมันต้องมี, ดีต่อใจ, พิกัดด่วน).
2. The caption must be strictly under 150 characters (excluding the Shopee link).
3. Include this Shopee link: {CONFIG['MY_SHOPEE_LINK']} at the very end of the caption.
4. Return ONLY the final caption text. Do not include any quotes, explanations, labels, or introductory text.
"""
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        caption = response.text
        if caption:
            return caption.strip()
    except errors.APIError as api_err:
        print(f"[ERROR] Gemini API Error: {api_err}")
    except Exception as e:
        print(f"[ERROR] Exception occurred during caption generation: {e}")
    return None


def post_to_facebook(caption):
    """Posts the generated caption message to Facebook Page Feed."""
    if not CONFIG["FB_PAGE_ID"] or not CONFIG["FB_PAGE_TOKEN"]:
        print("[WARN] FB_PAGE_ID or FB_PAGE_TOKEN is not configured. Skipping Facebook post.")
        return False

    url = f"https://graph.facebook.com/v18.0/{CONFIG['FB_PAGE_ID']}/feed"
    payload = {
        "message": caption,
        "access_token": CONFIG["FB_PAGE_TOKEN"]
    }

    try:
        response = requests.post(url, data=payload, timeout=10)
        if response.status_code == 200:
            post_id = response.json().get("id")
            print(f"[SUCCESS] Successfully posted to Facebook! Post ID: {post_id}")
            return True
        else:
            print(f"[ERROR] Facebook Graph API returned status code {response.status_code}: {response.text}")
    except Exception as e:
        print(f"[ERROR] Exception occurred while posting to Facebook: {e}")
    return False


def is_configured():
    """Checks if minimum keys and tokens are supplied."""
    required_keys = ["GEMINI_API_KEY", "X_BEARER_TOKEN", "FB_PAGE_ID", "FB_PAGE_TOKEN"]
    missing = [k for k in required_keys if not CONFIG[k]]
    if missing:
        print(f"[INFO] Missing/unconfigured keys: {', '.join(missing)}")
        print("[INFO] Please edit main.py and fill in the CONFIG dictionary before running.")
        return False
    return True


def main():
    print("=========================================")
    print("   Shopee Affiliate Auto-Bot Starting!   ")
    print("=========================================")

    processed_ids = load_processed_tweets()
    print(f"[INFO] Loaded {len(processed_ids)} previously processed tweet IDs.")

    while True:
        try:
            if not is_configured():
                print("[INFO] Waiting for valid configuration... Retrying in 60 seconds.")
                time.sleep(60)
                continue

            print(f"\n[INFO] Starting scanning cycle at {time.strftime('%Y-%m-%d %H:%M:%S')}")
            new_tweets = scan_tweets(processed_ids)

            if not new_tweets:
                print("[INFO] No new eligible tweets found in this cycle.")
            else:
                print(f"[INFO] Found {len(new_tweets)} eligible tweets to process.")
                for tweet in new_tweets:
                    tweet_id = tweet.get("id")
                    tweet_text = tweet.get("text")
                    print(f"\n[INFO] Processing Tweet ID: {tweet_id}")
                    print(f"[INFO] Original Tweet: {tweet_text[:60]}...")

                    # 1. Generate Caption with Gemini
                    caption = generate_caption(tweet_text)
                    if not caption:
                        print(f"[WARN] Skipped Tweet ID {tweet_id} because caption generation failed.")
                        continue

                    print(f"[INFO] Generated Caption: {caption}")

                    # 2. Post to Facebook
                    success = post_to_facebook(caption)
                    if success:
                        processed_ids.add(tweet_id)
                        save_processed_tweets(processed_ids)
                        # Sleep briefly to avoid rapid posting
                        time.sleep(10)

            # 3. Random Sleep between 15 and 30 minutes before next sweep
            sleep_minutes = random.randint(15, 30)
            print(f"\n[INFO] Cycle complete. Next scan in {sleep_minutes} minutes.")
            time.sleep(sleep_minutes * 60)

        except KeyboardInterrupt:
            print("\n[INFO] Bot stopped by user.")
            break
        except Exception as e:
            print(f"[CRITICAL ERROR] Critical unexpected error in main loop: {e}")
            print("[INFO] Retrying in 60 seconds...")
            time.sleep(60)


if __name__ == "__main__":
    main()
