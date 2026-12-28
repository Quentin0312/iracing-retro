// L'espace entre deux courbes, d'un point au suivant : ce que la première perd ou gagne sur la seconde. Fonction pure,
// testée sans navigateur.

interface Plotted {
  /** Abscisse de la donnée (un numéro de tour) : les deux courbes se comparent au même. */
  at: number;
  x: number;
  y: number;
}

const corner = (x: number, y: number) => `${x.toFixed(1)} ${y.toFixed(1)}`;

/**
 * Deux tracés SVG : `loss` là où la première courbe passe au-dessus de la seconde (un tour plus lent), `gain` là où elle
 * passe dessous. Entre deux points où elles se croisent, l'espace change de couleur au croisement. Rien là où il manque
 * un point à l'une des deux.
 */
export function gapArea(first: readonly Plotted[], second: readonly Plotted[]): { gain: string; loss: string } {
  const area = { gain: '', loss: '' };
  first.forEach((a, i) => {
    const b = first[i + 1];
    const j = second.findIndex((point) => point.at === a.at);
    const [c, d] = [second[j], second[j + 1]];
    if (!b || !c || !d || d.at !== b.at) return;
    const [from, to] = [c.y - a.y, d.y - b.y];
    const side = (above: number) => (above > 0 ? 'loss' : 'gain');
    if (from * to < 0) {
      const share = from / (from - to);
      const cross = corner(a.x + (b.x - a.x) * share, a.y + (b.y - a.y) * share);
      area[side(from)] += `M${corner(a.x, a.y)}L${cross}L${corner(c.x, c.y)}Z`;
      area[side(to)] += `M${corner(b.x, b.y)}L${corner(d.x, d.y)}L${cross}Z`;
    } else if (from !== 0 || to !== 0) {
      area[side(from || to)] += `M${corner(a.x, a.y)}L${corner(b.x, b.y)}L${corner(d.x, d.y)}L${corner(c.x, c.y)}Z`;
    }
  });
  return area;
}
