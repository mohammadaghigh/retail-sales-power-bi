# Sales went up, profit went down: a Power BI report

A retailer with 12 stores sold 2.2% more in 2025 than in 2024 and still made 0.8% less gross profit. A normal sales dashboard shows both numbers and stops there. I built this report to answer the next question: where did the money go?

![First page of the report](images/why_profit_fell.png)

## Questions the report answers

**Why did profit fall if sales grew?**
Higher volume added about €64,000 of gross profit. Customers bought slightly less profitable products, which took back €12,000. Lower prices and discounts took back another €59,000. Unit costs did not change. The result is €7,000 less than last year.

**Which category is responsible?**
Furniture. It was sold at an average discount of 11.8%, while the other categories stayed around 3%. Almost all of the €59,000 comes from there.

**Did the discounts at least bring in more units?**
No. Furniture sold about 1.9 units per sales line with or without a discount, and its total units went down a little. I checked this one in SQL, in the [sql-business-questions](https://github.com/mohammadaghigh/sql-business-questions) repository.

**Which stores missed the target?**
Seven of twelve. All three stores in the South were more than 12% short, so that looks like a regional problem and not a bad store manager.

![Second page of the report](images/stores_and_targets.png)

## What I would tell the sales manager

Stop the large furniture discounts, or limit them to a few products and compare. Then look at the South separately, because discounts do not explain its gap.

## How the profit split works

The change in gross profit is calculated for each product and then added up:

| Part | Meaning |
| --- | --- |
| Volume | more or fewer units, at last year's average profit per unit |
| Product mix | a shift towards products that earn more or less than average |
| Price and discounts | this year's units at the new price instead of the old one |
| Unit cost | this year's units at the new cost instead of the old one |

The four parts add up exactly to the total change. All measures, with a short description of each, are in [measures.json](measures.json).

## Opening the report

- `Retail profit bridge.pbix` opens directly with the data inside. I saved it with Power BI Desktop for Report Server, January 2026, so an older version may refuse it. To refresh the data, first change the `DataFolder` parameter to your own folder (Transform data, Edit parameters).
- `Retail profit bridge.pbit` is the empty template. It asks for the folder with the CSV files, for example `C:\retail-sales-power-bi\data`.

The model is a star schema: sales and monthly targets as fact tables, with date, product and store around them. `build_template.py` writes the template from code, so changes to the model can be compared in Git.

## About the data

The company does not exist. `make_data.py` generates the data, and I put the furniture discounts in on purpose, to test whether the report would find them.
