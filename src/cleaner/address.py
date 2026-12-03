from src.config import ADDRESS_MAX_LEN, ADDRESS_MIN_LEN


# Step 9: remove addresses outside 10-200 characters.
def fix_address(df, log):
    for i in df.index:
        address = df.at[i, "address"]
        if address is None:
            log.flag(i, "address_missing")
        elif not (ADDRESS_MIN_LEN <= len(address) <= ADDRESS_MAX_LEN):
            log.change(df, i, "address", "invalid address removed", address, "")
            log.flag(i, "address_invalid")
            df.at[i, "address"] = None
    return df
