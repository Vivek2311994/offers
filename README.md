# Cardex offers automation
1. Put these files in the root of your Cardex-repo (tools/ and .github/ folders; offers.json is generated).
2. Repo > Settings > Secrets > Actions: add FLIPKART_AFFILIATE_ID and FLIPKART_AFFILIATE_TOKEN (from your Flipkart Affiliate account).
3. Actions tab > "Update offers.json" > Run workflow. It then runs every 6 hours.
Edit tools/manual_offers.json for bank offers and for shops without a public API; it is merged into offers.json each run.
Run locally: python3 tools/generate_offers.py
