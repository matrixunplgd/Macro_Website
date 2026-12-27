const PATHS: Record<string, string> = {
  "/": "M3 13h8V3H3zm10 8h8V11h-8zM3 21h8v-6H3zM13 3v6h8V3z",
  "/brief": "M6 3h9l4 4v14H6zM9 10h7M9 14h7M9 18h4",
  "/currencies": "M4 20V10m6 10V4m6 16v-7m5 7H3",
  "/calendar": "M5 5h14v15H5zM5 10h14M9 3v4m6-4v4",
  "/indicators": "M4 4v16h16M7 15l4-5 3 3 5-7",
  "/central-banks": "M3 9l9-5 9 5zM5 10v8m5-8v8m4-8v8m5-8v8M3 20h18",
  "/yields": "M4 18c4-9 9-12 16-13M4 4v16h16",
  "/sentiment": "M4 16a8 8 0 0 1 16 0M12 16l4-5",
  "/pairs": "M4 8h13l-3-3m6 11H7l3 3",
  "/heatmaps": "M4 4h7v7H4zm9 0h7v7h-7zM4 13h7v7H4zm9 0h7v7h-7z",
  "/scanner": "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zm5 12 5 5",
  "/setups": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 5a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
  "/watchlist": "M12 4l2.5 5 5.500.8-4 3.900 1 5.500-5-2.600-5 2.600 1-5.500-4-3.900 5.500-.8z",
  "/performance": "M3 17l6-6 4 4 8-8m-6 0h6v6",
  "/alerts": "M6 16V11a6 6 0 0 1 12 0v5l2 2H4zm4 5h4",
  "/settings": "M4 7h10m4 0h2M4 17h4m4 0h8M16 5v4M10 15v4",
};

export const Icon = ({ name }: { name: string }) => (
  <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={PATHS[name]} />
  </svg>
);
