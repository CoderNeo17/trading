def charges(amount, side, product="MIS"):
    T = amount

    # STT
    if product == "CNC":
        stt = T * 0.001 if side == "SELL" else 0
    else:  # MIS intraday
        stt = T * 0.00025 if side == "SELL" else 0

    txn   = T * 0.0000307
    sebi  = T * 0.000001
    ipft  = T * 0.000001
    stamp = T * 0.00003 if side == "BUY" else 0
    gst   = txn * 0.18

    return round(stt + txn + sebi + ipft + stamp + gst, 2)
