export type HeroMetric = { title: string; copy: string };
export type OverviewItem = { title: string; value: string; detail: string };
export type ExampleCard = { label: string; title: string; copy: string };
export type FeatureSummary = { title: string; copy: string };
export type FeaturePanel = {
  label: string;
  title: string;
  body: string;
  bullets: string[];
};

export const heroMetrics: HeroMetric[] = [
  { title: "Game film", copy: "Direct uploads to your team library" },
  { title: "Draft stats", copy: "Available shooting data with coverage notes" },
  { title: "Team clips", copy: "Publish selected film ranges for members" },
];

export const overviewItems: OverviewItem[] = [
  {
    title: "Add film",
    value: "Upload",
    detail: "Choose authorized MP4 or MOV game film for your team.",
  },
  {
    title: "Explore the game",
    value: "Watch + inspect",
    detail: "Play ready film and inspect available draft stats without mandatory review.",
  },
  {
    title: "Work together",
    value: "Team workspace",
    detail: "Invite members and publish selected clips to the correct team.",
  },
];

export const exampleCards: ExampleCard[] = [
  {
    label: "Possession split",
    title: "Valley 64%",
    copy: "Central 36% • 52-possession sample",
  },
  {
    label: "Shooter spotlight",
    title: "#24 Lane",
    copy: "64% eFG last five games, best left-slot shooter.",
  },
  {
    label: "Handle watch",
    title: "#12 Brooks",
    copy: "18% turnover rate vs press, needs extra reps.",
  },
  {
    label: "Clip callout",
    title: "ATO slip finish",
    copy: "Shared with varsity staff and athlete in 30s.",
  },
];

export const featureSummary: FeatureSummary[] = [
  { title: "Film library", copy: "keeps uploads and clips together." },
  { title: "Draft breakdowns", copy: "make missing evidence explicit." },
  { title: "Optional review", copy: "lets your staff correct available events." },
];

export const featurePanels: FeaturePanel[] = [
  {
    label: "Stats intelligence",
    title: "Shooting breakdowns",
    body: "Explore available shot counts, shooting rates, and court zones with explicit uncertainty.",
    bullets: ["Game and season shooting views", "Coverage and small-sample notes", "Optional shot corrections"],
  },
  {
    label: "Clip locker",
    title: "Share and organize film",
    body: "Keep game film and selected clips in your team's workspace.",
    bullets: ["MP4 and MOV device uploads", "Select and preview film ranges", "Publish clips for team members"],
  },
  {
    label: "AI chat",
    title: "AIM assistant",
    body: "Ask questions about your team's available game data, not unsupported live-game predictions.",
    bullets: ["Team-scoped questions", "Available shot evidence and timestamps", "Explicit limits when data is missing"],
  },
  {
    label: "Team spaces",
    title: "Secure collaboration",
    body: "Give your staff a shared team library with membership-based access.",
    bullets: ["Team invitations", "Coach-managed optional rosters", "Shared game film and published clips"],
  },
];
