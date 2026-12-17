"""
Brand lexicon used to synthesize labelled bank narrations for the ML categorizer.

IMPORTANT: this is *synthetic weak supervision*, not real bank data. It exists so the
model can learn merchant-name semantics (e.g. 'pharmacy', 'petrol', 'cinema') beyond
the fixed regex list. Real accuracy must be measured on real, hand-labelled
statements; the user-correction feedback loop is how that data accumulates.
Scope: debit transactions only (income/refund/transfer logic stays rule-based).
"""

BRANDS = {
    "Food & Dining": ["Barbeque Nation", "Haldirams", "Behrouz Biryani", "Burger King", "Faasos", "Chaayos",
        "Third Wave Coffee", "Truffles Cafe", "Pizza Hut", "KFC", "Wow Momo", "Social Offline",
        "MTR Foods Restaurant", "Starbucks", "Subway", "Theobroma Bakery", "Ice Cream Parlour", "Biryani House"],
    "Groceries": ["DMart", "Reliance Fresh", "Nature's Basket", "More Supermarket", "Spencers Retail",
        "Milkbasket", "Licious", "FreshToHome", "Country Delight", "Star Bazaar", "Ratnadeep Supermarket",
        "Kirana Store", "Vegetable Mart", "Dairy Fresh Mart", "Zepto", "Blinkit"],
    "Transportation": ["HP Petrol Pump", "Indian Oil Fuel Station", "Bharat Petroleum", "Shell Fuel", "BMTC Bus Pass",
        "Namma Metro", "Delhi Metro Recharge", "FASTag Recharge", "Yulu Bikes", "Meru Cabs", "Uber India",
        "Rapido Bike Taxi", "Parking Charges", "Toll Plaza", "Ola Cabs", "Auto Rickshaw"],
    "Shopping": ["Myntra", "Ajio", "Meesho", "Nykaa Fashion", "Decathlon", "Lifestyle Stores", "Pantaloons",
        "Westside", "Croma Electronics", "Vijay Sales", "Zudio", "Max Fashion", "Tata Cliq", "Snapdeal",
        "Lenskart", "Reliance Digital", "Shoppers Stop", "Bata Showroom"],
    "Housing & Rent": ["House Rent", "Rent Payment", "Landlord Rent", "NoBroker Rent", "Society Maintenance",
        "Apartment Maintenance", "RentenPay", "Flat Rent", "PG Rent", "Housing Society Dues", "Maintenance Charges"],
    "Utilities": ["BESCOM Electricity", "Tata Power", "Adani Electricity", "BWSSB Water Bill", "Airtel Broadband",
        "ACT Fibernet", "Jio Fiber", "Vodafone Idea Recharge", "BSNL Bill", "Indane Gas", "HP Gas Cylinder",
        "Mahanagar Gas", "Electricity Board Bill", "Water Supply Board", "Tata Play DTH", "Piped Gas Bill"],
    "Healthcare": ["Apollo Pharmacy", "MedPlus", "Netmeds", "Practo Consultation", "Manipal Hospital", "Fortis Hospital",
        "Dr Lal PathLabs", "Thyrocare Diagnostics", "1mg Pharmacy", "Max Healthcare", "Dental Clinic",
        "Eye Care Hospital", "Wellness Forever Pharmacy", "Pharmeasy", "Metropolis Labs", "City Hospital"],
    "Education": ["Udemy Courses", "Coursera", "Byjus Learning", "Unacademy", "Vedantu", "upGrad Education",
        "College Tuition Fees", "School Fees", "Coaching Institute", "Exam Registration Fee", "Amazon Books",
        "Crossword Bookstore", "Skillshare", "Simplilearn", "University Fees", "Physics Wallah"],
    "Entertainment": ["PVR Cinemas", "INOX Movies", "BookMyShow", "Cinepolis", "Steam Games", "PlayStation Store",
        "Dream11", "Paytm Insider", "Wonderla Amusement", "Smaaash Gaming", "Bowling Alley", "Escape Room",
        "Concert Tickets", "Google Play Games", "Timezone Arcade", "Comedy Show Tickets"],
    "Travel": ["MakeMyTrip", "Goibibo", "IRCTC Train Ticket", "Cleartrip", "IndiGo Airlines", "Air India", "Vistara",
        "OYO Rooms", "Airbnb", "Taj Hotels", "RedBus", "Yatra Online", "EaseMyTrip", "Lemon Tree Hotels",
        "Treebo Hotels", "Thomas Cook Holidays"],
    "Subscriptions": ["Netflix", "Spotify", "Amazon Prime", "Disney Hotstar", "YouTube Premium", "Sony LIV",
        "Zee5", "Apple iCloud", "Google One Storage", "Adobe Creative Cloud", "Microsoft 365", "LinkedIn Premium",
        "Audible", "Notion Subscription", "ChatGPT Plus", "JioCinema Premium"],
    "Personal Care": ["Cult.fit Gym", "Gold's Gym", "Anytime Fitness", "Lakme Salon", "Naturals Salon", "Urban Company Spa",
        "Green Trends Salon", "Jawed Habib", "Sephora", "Purplle", "Body Shop", "Yoga Studio", "Spa and Wellness",
        "Barber Shop", "Beauty Parlour", "Nykaa Beauty"],
    "Investments": ["Zerodha", "Groww SIP", "Upstox", "HDFC Mutual Fund", "SBI Mutual Fund", "Kuvera", "Angel One",
        "ICICI Prudential SIP", "Coin by Zerodha", "NPS Contribution", "PPF Deposit", "Axis Mutual Fund",
        "Smallcase", "Paytm Money", "Recurring Deposit", "Stock Broking Charges"],
    "Cash Withdrawals": ["ATM WDL", "ATM CASH WITHDRAWAL", "NFS ATM WDL", "CASH WDL ATM", "SBI ATM WITHDRAWAL",
        "HDFC ATM CASH", "ICICI ATM WDL", "AXIS ATM CASH WDL", "ATM CASH", "CASH WITHDRAWAL"],
}
