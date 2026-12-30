import datetime as dt

import pytest

from marley import reader

NOW = dt.datetime(2026, 12, 26, 14, 0)

FILES = {
    "chase_checking": (
        'Details,Posting Date,Description,Amount,Type,Balance,Check or Slip #\nDEBIT,12/15/2026,"NETFLIX.COM 866-579-7172 CA",-15.49,ACH_DEBIT,1234.56,,\nCREDIT,12/14/2026,"PAYROLL ACME INC",2100.00,ACH_CREDIT,1250.05,,\nDEBIT,12/13/2026,"KROGER #412 COLUMBUS OH",-82.17,DEBIT_CARD,,,\n',
        {"netflix": 15.49, "kroger": 82.17},
    ),
    "chase_card": (
        "Transaction Date,Post Date,Description,Category,Type,Amount,Memo\n12/12/2026,12/14/2026,TARGET 00012345,Shopping,Sale,-54.20,\n12/10/2026,12/10/2026,Payment Thank You-Mobile,,Payment,400.00,\n12/09/2026,12/10/2026,SHELL OIL 5744,Gas,Sale,-41.05,\n",
        {"target": 54.20, "shell": 41.05},
    ),
    "bofa": (
        'Description,,Summary Amt.\nBeginning balance as of 12/01/2026,,"2,500.00"\nTotal credits,,"1,900.00"\nTotal debits,,"-120.40"\nEnding balance as of 12/20/2026,,"4,279.60"\n\nDate,Description,Amount,Running Bal.\n12/01/2026,Beginning balance as of 12/01/2026,,"2,500.00"\n12/03/2026,"COMCAST CABLE COMM DES:INTERNET","-79.99","2,420.01"\n12/05/2026,"ACME PAYROLL","1,900.00","4,320.01"\n12/07/2026,"STARBUCKS STORE 1123","-6.45","4,313.56"\n',
        {"comcast": 79.99, "starbucks": 6.45},
    ),
    "wells_fargo": (
        '"12/18/2026","-45.10","*","","PURCHASE AUTHORIZED ON 12/17 WHOLE FOODS"\n"12/16/2026","1500.00","*","","ACME DIRECT DEP"\n"12/14/2026","-12.00","*","","SPOTIFY USA"\n',
        {"whole foods": 45.10, "spotify": 12.0},
    ),
    "capital_one": (
        "Transaction Date,Posted Date,Card No.,Description,Category,Debit,Credit\n2026-12-11,2026-12-12,1234,AMAZON MKTPL,Merchandise,33.10,\n2026-12-09,2026-12-09,1234,CAPITAL ONE MOBILE PYMT,Payment/Credit,,250.00\n2026-12-08,2026-12-09,1234,CHIPOTLE 2201,Dining,14.75,\n",
        {"amazon": 33.10, "chipotle": 14.75},
    ),
    "citi": (
        'Status,Date,Description,Debit,Credit\nCleared,12/14/2026,"COSTCO WHSE #0123",210.33,\nCleared,12/10/2026,"ONLINE PAYMENT, THANK YOU",,-300.00\n',
        {"costco": 210.33},
    ),
    "amex": (
        "Date,Description,Card Member,Account #,Amount\n12/15/2026,DELTA AIR LINES,P VERMA,-11009,245.60\n12/12/2026,AUTOPAY PAYMENT - THANK YOU,P VERMA,-11009,-512.00\n12/11/2026,TRADER JOE'S #123,P VERMA,-11009,63.18\n12/09/2026,HULU,P VERMA,-11009,18.99\n",
        {"delta": 245.60, "trader joe": 63.18, "hulu": 18.99},
    ),
    "discover": (
        'Trans. Date,Post Date,Description,Amount,Category\n12/14/2026,12/14/2026,"WALGREENS #5512",22.40,"Merchandise"\n12/11/2026,12/11/2026,"DIRECTPAY FULL BALANCE",-180.22,"Payments and Credits"\n12/08/2026,12/08/2026,"UBER TRIP",17.35,"Travel/ Entertainment"\n',
        {"walgreens": 22.40, "uber": 17.35},
    ),
    "apple_card": (
        'Transaction Date,Clearing Date,Description,Merchant,Category,Type,Amount (USD),Purchased By\n12/13/2026,12/14/2026,"APPLE.COM/BILL","Apple Services","Other","Purchase","9.99","Pranav"\n12/02/2026,12/02/2026,"ACH DEPOSIT INTERNET TRANSFER","Ach Deposit","Payment","Payment","-120.00","Pranav"\n',
        {"apple": 9.99},
    ),
    "monzo": (
        "Transaction ID,Date,Time,Type,Name,Emoji,Category,Amount,Currency,Local amount,Local currency,Notes and #tags,Address,Receipt,Description,Category split,Money Out,Money In\ntx_1,14/12/2026,10:01:22,Card payment,Tesco,,Groceries,-23.40,GBP,-23.40,GBP,,,,TESCO STORES 3321,,-23.40,\ntx_2,12/12/2026,09:00:00,Faster payment,ACME LTD,,Income,1800.00,GBP,1800.00,GBP,,,,SALARY,,,1800.00\n",
        {"tesco": 23.40},
    ),
    "barclays": (
        "Number,Date,Account,Amount,Subcategory,Memo\n ,16/12/2026,20-00-00 12345678,-34.99,Direct Debit,VIRGIN MEDIA\n ,15/12/2026,20-00-00 12345678,950.00,Credit,ACME LTD\n",
        {"virgin": 34.99},
    ),
    "lloyds": (
        "Transaction Date,Transaction Type,Sort Code,Account Number,Transaction Description,Debit Amount,Credit Amount,Balance\n17/12/2026,DD,'30-00-00,12345678,OCTOPUS ENERGY,96.12,,1200.00\n16/12/2026,FPI,'30-00-00,12345678,ACME,,1500.00,1296.12\n",
        {"octopus": 96.12},
    ),
    "paypal": (
        '"Date","Time","TimeZone","Name","Type","Status","Currency","Gross","Fee","Net","Balance"\n"12/14/2026","10:00:00","PST","Etsy, Inc.","Express Checkout Payment","Completed","USD","-24.00","0.00","-24.00","0.00"\n"12/14/2026","10:00:00","PST","","Bank Deposit to PP Account","Completed","USD","24.00","0.00","24.00","24.00"\n',
        {"etsy": 24.0},
    ),
    "german": (
        "Buchungstag;Beguenstigter;Verwendungszweck;Betrag;Waehrung\n14.12.2026;REWE Markt;Einkauf;-45,67;EUR\n12.12.2026;ACME GmbH;Gehalt;2.100,00;EUR\n",
        {"rewe": 45.67},
    ),
    "ofx": (
        "OFXHEADER:100\nDATA:OFXSGML\nVERSION:102\n\n<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>USD<BANKTRANLIST><DTSTART>20261201<DTEND>20261220\n<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261215120000[-5:EST]<TRNAMT>-15.49<FITID>1<NAME>NETFLIX.COM\n</STMTTRN>\n<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261214<TRNAMT>2100.00<FITID>2<NAME>PAYROLL\n</STMTTRN>\n<STMTTRN><TRNTYPE>POS<DTPOSTED>20261213<TRNAMT>-82.17<FITID>3<NAME>KROGER &amp; CO<MEMO>COLUMBUS</STMTTRN>\n</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>",
        {"netflix": 15.49, "kroger": 82.17},
    ),
}


@pytest.mark.parametrize("name", FILES)
def test_a_bank_file(name):
    text, want = FILES[name]
    us = name not in ("monzo", "barclays", "lloyds", "german")
    spent, symbol = reader.transactions(text, us, NOW)
    rows = [(w.lower(), v) for _, w, v in spent]
    assert len(rows) == len(want), rows
    for k, v in want.items():
        assert any(k in n and a == v for n, a in rows), (k, v, rows)
    assert symbol == {"monzo": "£", "german": "€", "paypal": "$", "ofx": "$", "apple_card": ""}.get(
        name, ""
    )


def test_filling_up_every_week_is_not_a_subscription(tmp_path):
    from marley.core import Marley

    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    rows = "Date,Description,Amount\n" + "".join(
        f"{NOW.date() - dt.timedelta(days=7 * n + 1)},RIVERSIDE GAS STATION,-{40 + n}.10\n{NOW.date() - dt.timedelta(days=30 * n + 2)},CITY GAS AND ELECTRIC,-{80 + n}.00\n"
        for n in range(5)
    )
    p = m.give("a.csv", rows)
    assert [c["fields"]["title"] for c in p["changes"]] == [
        "City Gas And Electric"
    ] and "went from" not in p["said"]
