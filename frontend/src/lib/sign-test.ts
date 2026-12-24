/**
 * The arithmetic of the sign-test toy, the only calculation in the browser. The verdicts of real rows
 * are never made here: they stand in results.json.
 */
export type Toss = {
  /** Questions won, if luck alone decides. */
  won: number;
  chance: number;
  /** At least as uneven as the chosen split, on either side. */
  uneven: boolean;
};

export function signTest(won: number, lost: number): { tosses: Toss[]; chance: number } {
  const n = won + lost;
  const most = Math.max(won, lost);
  let ways = 1;
  const tosses = Array.from({ length: n + 1 }, (_, k) => {
    if (k > 0) ways = (ways * (n - k + 1)) / k;
    return { won: k, chance: ways / 2 ** n, uneven: Math.max(k, n - k) >= most };
  });
  return { tosses, chance: Math.min(1, tosses.reduce((sum, toss) => sum + (toss.uneven ? toss.chance : 0), 0)) };
}

/** "2.2 of 100 tries" */
export function outOfHundred(chance: number): string {
  const share = chance * 100;
  if (share < 0.1) return 'fewer than 1 in 1,000 tries';
  return `${share < 10 ? +share.toFixed(1) : Math.round(share)} of 100 tries`;
}
