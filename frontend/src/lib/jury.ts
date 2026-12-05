export function juryModeEnabled(): boolean {
  return process.env.NEXT_PUBLIC_GROUNDTRUTH_JURY === "true";
}

export const juryCampaign = {
  pack: "support-rag",
  baseline: "targets/stub-v1.yaml",
  candidate: "targets/stub-v1.yaml",
  repeats: 1,
  no_cache: true,
} as const;
