import pandas as pd
import matplotlib.pyplot as plt

# Load log file
df = pd.read_csv("ltp_ewmp_log.csv")

# Plot
plt.figure()
plt.plot(df["ltp"], label="LTP")
plt.plot(df["ewmp"], label="EWMP")
# plt.plot(df["diff"], label="LTP - EWMP", linestyle='--')
plt.xlabel("Ticks")
plt.ylabel("Price")
plt.title("LTP vs EWMP")
plt.legend()
plt.show()

# plt.figure()
# df["z"] = (df["ltp"] - df["ewmp"]) / df["diff"].rolling(100).std()
# plt.plot(df["z"])
# plt.axhline(0.01)
# plt.axhline(-0.01)
# plt.show()