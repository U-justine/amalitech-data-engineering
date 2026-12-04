# Reflection: Data Quality & Privacy

All the numbers here come from my pipeline run on [customers_raw.csv](data/raw/customers_raw.csv).

## 1. Top 5 data quality issues

| # | Issue I found | What I did | What would happen if I ignored it |
|---|---------------|------------|-----------------------------------|
| 1 | **Duplicate `customer_id`**: ids 31, 57, 61 and 64 each belonged to two different people | Kept the first row. For the second row I took the real id from the email (`anthony.davis165@` → 165), and those ids filled the 4 gaps in the sequence exactly | Transactions would go to the wrong customer. If I had just deleted "duplicates", I would have lost 4 real customers. |
| 2 | **Wrong incomes**: 4 negative, 4 above $10M, 4 missing | Removed the bad value and flagged the row | The average income was **$872,601** instead of **$130,584**, almost 7 times too high. |
| 3 | **Broken dates**: mixed formats, dates that don't exist (`2024-02-30`), people over 150 years old, birthdays in the future | Converted the good ones to `YYYY-MM-DD`, removed the rest and flagged them | Any age check, like for KYC or product eligibility, would give wrong results. |
| 4 | **Messy names**: extra spaces, ALL CAPS, junk like `123456` and `O'Br13n`, blanks | Trimmed and used Title Case, removed the junk, and **got 11 names back** from `first.last@` emails | Matching customers and sending letters would fail. |
| 5 | **Bad contact and status data**: fake phones (`555-CALL-NOW`), invalid emails, 12 statuses not in the allowed list | Put phones in `XXX-XXX-XXXX`, lowercased statuses, removed what couldn't be fixed and flagged it | 16 customers can't be fully contacted, and status reports would show values like `ACTIVE-ish`. |

In total, **92 of 220 rows (41.8%)** broke at least one rule. After cleaning, every value passes, and **72 rows (32.7%)** are flagged `needs_review`.

## 2. Risk assessment

Seven of the ten columns are PII. Email, phone, date of birth, address and income are the most sensitive. What surprised me most is that **200 of 220 customers (90.9%)** have a full "identity kit": name, birth date, address and a way to contact them. That's enough for someone to pretend to be them at a bank. I also found that birth date plus ZIP code is unique for every customer who has both, so just removing names would not make this file anonymous.

The customers live in 10 US states, 18 of them in California, so a leak would fall under state breach-notice laws and CCPA. For customers, it could mean identity theft, phishing that uses their real details, and SIM-swap attacks. For the company, it means notifying everyone, dealing with regulators and losing trust. Birth date, address and income are the worst to lose because, unlike a password, people can't change them.

**What I would recommend:** only share the [masked file](src/masker.py), encrypt the raw and cleaned files and limit who can open them, keep only the fields that are really needed, and delete raw extracts after a set time.

## 3. Masking trade-offs

| Field | Masked as | Still useful for | What we lose |
|-------|-----------|------------------|--------------|
| Name | `J***` | Not much | Matching and personal messages |
| Email | `j***@gmail.com` | Seeing which email providers customers use | Contacting customers, finding duplicates |
| Phone | `***-***-4567` | Confirming a caller | Area code |
| DOB | `1985-**-**` | Age groups | Exact age |
| Address | `[MASKED ADDRESS]` | Nothing | All location info; keeping the state would still allow regional analysis |
| Income | Band, e.g. `100k-150k` | Segmentation | Exact averages |

The biggest downside I noticed is that masked values can't be joined with other data. If I needed that, I would use **tokenization**, where each value always gets the same token, so joins still work without showing the real value. Different teams could also get different levels of masking depending on what they need.

## 4. Validation strategy

I wrote my own [validator](src/validator.py) with pandas instead of using a library. I liked that I could run exactly the same rules on the raw and the cleaned data, so the comparison is fair: **101 failures went down to 0**, and each one is listed with its line, column, rule and value.

The format rules caught every bad date and phone, and the plausibility rules caught values that looked fine but were impossible. There are some limits, though. "Passes" partly means "blanked and flagged", not fixed. The rules check the format, not whether the value is true (`555-123-4567` passes). And I only have a few cross-field checks. For example, nothing checks that a customer was an adult when they opened their account.

## 5. Production operations

- **Scheduling:** run it every day when the new file arrives, with cron or Airflow.
- **Failures:** every stage in [pipeline.py](pipeline.py) is logged and timed. If something breaks, it exits with code 1 so the scheduler can send an alert, and if the leak check finds real PII, the masked file is never saved.
- **Monitoring:** send an alert if the share of flagged rows suddenly goes up, because that usually means something changed in the source system.
- **Audit:** the [execution report](reports/pipeline_execution_report.txt) keeps the run id, the input file's SHA-256 hash and the row counts for each stage.

## 6. What I learned

1. **Read everything as text first.** Otherwise pandas guesses the types and hides what really came in.
2. **Flag instead of deleting.** The "duplicates" turned out to be real, different customers.
3. **A few bad values can ruin a whole metric.** Four incomes made the average almost 7 times too high.
4. **Other columns can help fix a field**, but only when a second field confirms it.
5. **Removing names doesn't make data anonymous.** Birth date and ZIP code alone were enough to single people out.
6. **Problems should be fixed at the source.** Junk like `555-CALL-NOW` showing up again and again means the input form doesn't check what people type.
