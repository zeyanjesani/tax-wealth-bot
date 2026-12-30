# make_sample_data.py
# Creates the made-up Reddit posts, headlines, and prices used by --demo.
# None of this is real market data. Run once: python make_sample_data.py

import json
import os
import random

random.seed(7)
folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(folder, exist_ok=True)

# (start price, daily drift) — drift shapes the fake trend
price_setup = {
    "VOO": (560, 0.0006), "AAPL": (230, 0.0010), "MSFT": (480, 0.0012),
    "NVDA": (180, 0.0030), "AMZN": (220, 0.0004), "GOOGL": (250, 0.0015),
    "META": (700, -0.0008), "TSLA": (420, -0.0025), "JPM": (300, 0.0002),
}
prices = {}
for ticker, (start, drift) in price_setup.items():
    series = []
    price = start
    for day in range(90):
        price = price * (1 + drift + random.gauss(0, 0.012))
        series.append(round(price, 2))
    prices[ticker] = series

reddit = {
    "AAPL": ["AAPL steady as always, holding long term", "iPhone sales beat but services growth slowing",
             "Not excited about AAPL here, fairly priced", "Bought some AAPL calls ahead of earnings"],
    "MSFT": ["MSFT Azure growth is insane, very bullish", "Copilot adoption looking strong",
             "MSFT is my safest holding, love it", "Added more MSFT on the dip"],
    "NVDA": ["NVDA to the moon, data center demand is unreal", "Bullish on NVDA, record quarter again",
             "Valuation is stretched but momentum is huge", "NVDA calls printing", "Worried about NVDA export limits"],
    "AMZN": ["AMZN AWS solid but retail margins meh", "Holding AMZN, nothing exciting",
             "AMZN layoffs again, not sure how to feel"],
    "GOOGL": ["GOOGL is cheap for what it is, bullish", "Gemini is catching up fast",
              "Antitrust case still a risk for GOOGL", "Search revenue beat expectations"],
    "META": ["META spending way too much on AI, bearish", "Bagholder on META since the drop",
             "META ad revenue still strong though", "Sold my META, capex is out of control"],
    "TSLA": ["TSLA deliveries miss again, puts", "TSLA tanking, sales down in Europe",
             "Robotaxi hype won't save this", "Bearish on TSLA until margins recover", "TSLA squeeze incoming? doubt it"],
    "JPM": ["JPM boring but reliable dividend", "Banks look fine, JPM holding up"],
}

news = {
    "AAPL": ["Apple beats revenue estimates as iPhone demand holds", "Apple faces EU fine over App Store rules",
             "Analysts keep neutral rating on Apple", "Apple announces record buyback"],
    "MSFT": ["Microsoft cloud revenue surges 35%", "Microsoft upgraded to outperform by analysts",
             "Microsoft expands AI data centers", "Microsoft raises guidance for next quarter"],
    "NVDA": ["Nvidia posts record data center sales", "Nvidia shares rally on strong AI demand",
             "Regulators probe chip export rules", "Nvidia upgraded as supply improves", "Nvidia guidance tops estimates"],
    "AMZN": ["Amazon announces layoffs in retail division", "AWS revenue grows in line with expectations",
             "Amazon expands same-day delivery"],
    "GOOGL": ["Alphabet search revenue beats estimates", "Google faces new antitrust lawsuit",
              "Alphabet cloud growth accelerates", "Analysts upgrade Alphabet on AI progress"],
    "META": ["Meta shares plunge on higher spending forecast", "Meta downgraded over capex concerns",
             "Meta ad sales rise 18%", "Meta faces lawsuit over teen safety"],
    "TSLA": ["Tesla deliveries miss estimates for second quarter", "Tesla European sales plunge",
             "Tesla downgraded on margin pressure", "Tesla recall affects 200,000 vehicles", "Tesla robotaxi launch delayed"],
    "JPM": ["JPMorgan earnings in line with estimates", "JPMorgan raises dividend"],
}

for name, data in [("sample_prices.json", prices), ("sample_reddit.json", reddit), ("sample_news.json", news)]:
    with open(os.path.join(folder, name), "w") as file:
        json.dump(data, file, indent=1)
print("Sample data written to data/")
