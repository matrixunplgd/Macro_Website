// Links to the chart pages on Trading Economics. They only open their site; nothing is fetched.
const COUNTRY: Record<string, string> = {
  USD: "united-states", EUR: "euro-area", GBP: "united-kingdom", JPY: "japan",
  CHF: "switzerland", CAD: "canada", AUD: "australia", NZD: "new-zealand",
};
const PAGE: Record<string, string> = {
  cpi_yoy: "inflation-cpi", unemployment: "unemployment-rate", jobs_change: "employment-change",
  gdp_qoq: "gdp-growth", gdp_yoy: "gdp-growth-annual", policy_rate: "interest-rate", equity: "stock-market",
};

export function teUrl(currency: string, code: string): string | null {
  const page = code === "jobs_change" && currency === "USD" ? "non-farm-payrolls" : PAGE[code];
  return COUNTRY[currency] && page ? `https://tradingeconomics.com/${COUNTRY[currency]}/${page}` : null;
}
