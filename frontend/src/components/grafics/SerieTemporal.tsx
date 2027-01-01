/**
 * Gràfic de línies en SVG (una sola escala Y). Línies de 2 px, punts amb
 * anell de superfície, etiqueta directa al final, creu que segueix el punter
 * (i les fletxes del teclat) i, sempre, la mateixa informació en una taula.
 * Opcionalment marca dies amb una banda de fons (p. ex. dies «amb origen»).
 */
import { useState, type KeyboardEvent, type PointerEvent } from 'react';
import { useAmplada } from '../../lib/useApi';
import { sostre, ticks } from '../../lib/escala';

export interface Serie { clau: string; nom: string; classe: 's1' | 's2' | 's3'; valors: (number | null)[]; discontinua?: boolean }

interface Props {
  titol: string;
  x: string[];
  etiquetaX: (i: number) => string;
  detallX?: (i: number) => string;
  series: Serie[];
  formatY: (n: number) => string;
  /** Format del valor al globus i a la taula (per defecte, formatY). */
  formatValor?: (n: number | null, serie: Serie, i: number) => string;
  bandes?: boolean[];
  nomBanda?: string;
  maxY?: number;
  alcada?: number;
  /** L'últim punt és un dia que encara no s'ha acabat (avui): el darrer tram va puntejat i diu «en curs». */
  darrerEnCurs?: boolean;
}


export function SerieTemporal({ titol, x, etiquetaX: etiquetaBase, detallX: detallBase = etiquetaBase, series, formatY, formatValor, bandes, nomBanda, maxY, alcada = 240, darrerEnCurs = false }: Props) {
  const [ref, amplada] = useAmplada<HTMLDivElement>();
  const [actiu, setActiu] = useState<number | null>(null);
  const fv = formatValor ?? ((n: number | null) => (n === null ? '—' : formatY(n)));

  const m = { e: 44, d: 64, s: 12, i: 28 };
  const w = Math.max(280, amplada);
  const h = alcada;
  const pw = w - m.e - m.d, ph = h - m.s - m.i;
  const n = x.length;
  const enCurs = darrerEnCurs && n > 1;
  const etiquetaX = (i: number) => (enCurs && i === n - 1 ? 'avui' : etiquetaBase(i));
  const detallX = (i: number) => (enCurs && i === n - 1 ? `${detallBase(i)} · en curs, el dia no s’ha acabat` : detallBase(i));
  const tots = series.flatMap((s) => s.valors.filter((v): v is number => v !== null));
  const ymax = maxY ?? sostre(Math.max(0, ...tots) * 1.08);
  const pas = n > 1 ? pw / (n - 1) : 0;
  const px = (i: number) => m.e + (n > 1 ? i * pas : pw / 2);
  const py = (v: number) => m.s + ph - (v / ymax) * ph;
  const ticksY = ticks(ymax);
  const cadaX = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(pw / 64))));

  const cami = (s: Serie, fins = n) => {
    let d = '';
    s.valors.forEach((v, i) => { if (v === null || i >= fins) return; d += `${d && s.valors[i - 1] !== null ? 'L' : 'M'}${px(i).toFixed(1)},${py(v).toFixed(1)}`; });
    return d;
  };
  // Tram d'avui (en curs): del penúltim al darrer punt, puntejat, perquè una baixada a mig dia no sembli una caiguda.
  const tramEnCurs = (s: Serie) => {
    const a = s.valors[n - 2], b = s.valors[n - 1];
    return a === null || b === null ? '' : `M${px(n - 2).toFixed(1)},${py(a).toFixed(1)}L${px(n - 1).toFixed(1)},${py(b).toFixed(1)}`;
  };

  // Etiquetes directes al final, només si no es trepitgen (si no, ja hi ha la llegenda).
  const finals = series.filter((s) => !s.discontinua).map((s) => {
    let i = s.valors.length - 1;
    while (i >= 0 && s.valors[i] === null) i--;
    return i >= 0 ? { s, i, y: py(s.valors[i] as number) } : null;
  });
  const xoquen = finals.length === 2 && finals[0] && finals[1] && Math.abs(finals[0].y - finals[1].y) < 16;

  const mou = (e: PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const rx = ((e.clientX - r.left) / r.width) * pw;
    setActiu(Math.max(0, Math.min(n - 1, n > 1 ? Math.round(rx / pas) : 0)));
  };
  const tecla = (e: KeyboardEvent<SVGSVGElement>) => {
    if (e.key === 'ArrowRight') { setActiu((a) => Math.min(n - 1, (a ?? -1) + 1)); e.preventDefault(); }
    if (e.key === 'ArrowLeft') { setActiu((a) => Math.max(0, (a ?? n) - 1)); e.preventDefault(); }
    if (e.key === 'Escape') setActiu(null);
  };

  const globusEsquerra = actiu !== null && px(actiu) > w * 0.6;

  return (
    <figure className="grafic" style={{ margin: 0 }}>
      <ul className="llegenda">
        {series.map((s) => <li key={s.clau}><span className={`clau-linia bg-${s.classe}${s.discontinua ? ' discontinua' : ''}`} aria-hidden="true" />{s.nom}</li>)}
        {bandes?.some(Boolean) && nomBanda && <li><span className="clau-banda" aria-hidden="true" />{nomBanda}</li>}
        {enCurs && <li className="muted"><span className="clau-linia discontinua" aria-hidden="true" />Avui, en curs</li>}
      </ul>
      <div ref={ref} style={{ position: 'relative' }}>
        <svg width={w} height={h} role="img" aria-label={`${titol}. Fes servir les fletxes per recórrer els dies; les dades també són a la taula de sota.`} tabIndex={0} onKeyDown={tecla} onBlur={() => setActiu(null)}>
          {bandes?.map((b, i) => {
            if (!b) return null;
            const x0 = Math.max(m.e, px(i) - (n > 1 ? pas / 2 : pw / 2));
            const x1 = Math.min(w - m.d, px(i) + (n > 1 ? pas / 2 : pw / 2));
            return <rect key={`b${i}`} className="banda" x={x0} y={m.s} width={Math.max(0, x1 - x0)} height={ph} />;
          })}
          {ticksY.map((t) => (
            <g key={t}>
              <line className={t === 0 ? 'eix' : 'grid'} x1={m.e} x2={w - m.d} y1={py(t)} y2={py(t)} />
              <text x={m.e - 8} y={py(t)} dy="0.32em" textAnchor="end">{formatY(t)}</text>
            </g>
          ))}
          {x.map((_, i) => (i % cadaX === 0 || i === n - 1) && (n - 1 - i >= cadaX / 2 || i === n - 1) && (
            <text key={`x${i}`} x={px(i)} y={h - 8} textAnchor="middle">{etiquetaX(i)}</text>
          ))}
          {series.map((s) => <path key={s.clau} className={`linia ${s.classe}${s.discontinua ? ' discontinua' : ''}`} d={cami(s, enCurs && !s.discontinua ? n - 1 : n)} />)}
          {enCurs && series.filter((s) => !s.discontinua).map((s) => <path key={`${s.clau}-avui`} className={`linia ${s.classe} en-curs`} d={tramEnCurs(s)} />)}
          {/* Si hi ha dies buits (p. ex. només dies de pluja), cada dia amb dades porta el seu punt. */}
          {series.map((s) => s.valors.some((v) => v === null) && s.valors.map((v, i) => v !== null && (
            <circle key={`${s.clau}-${i}`} className={`punt f${s.classe.slice(1)}${s.discontinua ? ' buit' : ''}`} cx={px(i)} cy={py(v)} r={3} />
          )))}
          {finals.map((f) => f && (
            <g key={`f${f.s.clau}`}>
              <circle className={`punt f${f.s.classe.slice(1)}`} cx={px(f.i)} cy={f.y} r={4} />
              {!xoquen && <text className="etiqueta-directa" x={px(f.i) + 8} y={f.y} dy="0.32em">{formatY(f.s.valors[f.i] as number)}</text>}
            </g>
          ))}
          {actiu !== null && (
            <g>
              <line className="creu" x1={px(actiu)} x2={px(actiu)} y1={m.s} y2={m.s + ph} />
              {series.map((s) => s.valors[actiu] !== null && (
                <circle key={s.clau} className={`punt f${s.classe.slice(1)}`} cx={px(actiu)} cy={py(s.valors[actiu] as number)} r={4.5} />
              ))}
            </g>
          )}
          <rect x={m.e - pas / 2} y={m.s} width={pw + pas} height={ph} fill="transparent" onPointerMove={mou} onPointerLeave={() => setActiu(null)} />
        </svg>
        {actiu !== null && (
          <div className="globus" style={{ top: 8, left: globusEsquerra ? undefined : px(actiu) + 12, right: globusEsquerra ? w - px(actiu) + 12 : undefined }} aria-live="polite">
            <div className="titol-globus">{detallX(actiu)}{bandes?.[actiu] && nomBanda ? ` · ${nomBanda.toLowerCase()}` : ''}</div>
            {series.map((s) => (
              <div key={s.clau} className="fila-globus"><span className={`clau-linia bg-${s.classe}`} aria-hidden="true" /><b>{fv(s.valors[actiu], s, actiu)}</b><span className="nom">{s.nom}</span></div>
            ))}
          </div>
        )}
      </div>
      <details className="veure-taula">
        <summary>Veure les dades en una taula</summary>
        <div className="taula-wrap">
          <table>
            <caption>{titol}</caption>
            <thead><tr><th scope="col">Dia</th>{series.map((s) => <th key={s.clau} scope="col" className="n">{s.nom}</th>)}{nomBanda && bandes && <th scope="col">{nomBanda}</th>}</tr></thead>
            <tbody>
              {x.map((_, i) => (
                <tr key={i}><th scope="row" style={{ textTransform: 'none', letterSpacing: 0, color: 'var(--fg)', fontWeight: 500 }}>{detallX(i)}</th>
                  {series.map((s) => <td key={s.clau} className="n">{fv(s.valors[i], s, i)}</td>)}
                  {nomBanda && bandes && <td>{bandes[i] ? 'Sí' : 'No'}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
