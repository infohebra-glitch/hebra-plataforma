import { useState } from 'react';
import { Link } from 'react-router-dom';
import { analitica } from '../api/endpoints';
import type { AjustModel, AjustTalla, CellaTalla, Talles as TTalles, VendesPerdudes } from '../api/types';
import { Buit, Consulta, Esquelet } from '../components/Estat';
import { Columnes } from '../components/grafics/Columnes';
import { CorbaTalles } from '../components/grafics/CorbaTalles';
import { MapaCalor } from '../components/grafics/MapaCalor';
import { Seccio, TitolPagina } from '../components/TitolPagina';
import { useFiltre } from '../context/Filtre';
import { MOSTRA_MINIMA } from '../lib/etiquetes';
import { deCada, diaCurt, eur, pct } from '../lib/format';
import { useApi } from '../lib/useApi';

const ORDRE = ['XXS', 'XS', 'S', 'M', 'L', 'XL', 'XXL'];
function ordenaTalles(t: string[]): string[] {
  return [...new Set(t)].sort((a, b) => {
    const ia = ORDRE.indexOf(a), ib = ORDRE.indexOf(b);
    if (ia >= 0 && ib >= 0) return ia - ib;
    if (ia >= 0) return -1;
    if (ib >= 0) return 1;
    return Number(a) - Number(b) || a.localeCompare(b);
  });
}

function Mapa({ taula, sistema }: { taula: CellaTalla[]; sistema: 'lletres' | 'numeros' }) {
  const files = taula.filter((c) => (ORDRE.includes(c.talla) ? sistema === 'lletres' : sistema === 'numeros'));
  if (!files.length) return null;
  const cats = [...new Set(files.map((c) => c.categoria))].sort((a, b) => a.localeCompare(b, 'ca'));
  const talles = ordenaTalles(files.map((c) => c.talla));
  const troba = (cat: string, t: string) => files.find((c) => c.categoria === cat && c.talla === t);
  return (
    <MapaCalor
      titol={`Conversió per categoria i talla (${sistema === 'lletres' ? 'talles en lletres' : 'talles numèriques'})`}
      capFila="Categoria"
      files={cats.map((c) => ({ clau: c, nom: c }))}
      columnes={talles.map((t) => ({ clau: t, nom: t }))}
      llegendaEscala={['menys conversió', 'més']}
      cel={(cat, t) => {
        const c = troba(cat, t);
        if (!c) return { v: null, text: <span className="muted">·</span>, titol: 'No es fa en aquesta talla' };
        const petita = c.proves < MOSTRA_MINIMA;
        return {
          v: c.conversio,
          titol: `${cat} ${t}: ${deCada(c.compres, c.proves)} proves acaben en compra${petita ? ' (mostra petita)' : ''}`,
          text: <>{pct(c.conversio)}<small style={{ display: 'block', fontSize: 11, opacity: 0.8 }}>{c.proves} pr.{petita ? '*' : ''}</small></>,
        };
      }}
    />
  );
}

function Corbes({ corba }: { corba: TTalles['corba'] }) {
  const [sel, setSel] = useState(corba[0]?.model ?? '');
  const c = corba.find((x) => x.model === sel) ?? corba[0];
  if (!c) return <Buit titol="Encara no hi ha prou dades">Calen proves i compres per talla per proposar una corba.</Buit>;
  return (
    <div className="reixa-2">
      <div className="panell">
        <label className="camp" style={{ marginBottom: 12, maxWidth: 320 }}><span>Model</span>
          <select value={c.model} onChange={(e) => setSel(e.target.value)}>
            {corba.map((x) => <option key={x.model} value={x.model}>{x.nom}</option>)}
          </select>
        </label>
        <CorbaTalles titol={`Corba proposada per a ${c.nom}`} files={c.talles} />
      </div>
      <div className="panell" style={{ padding: 0 }}>
        <div className="taula-wrap">
          <table>
            <caption className="sr-only">Corba de talles de {c.nom}</caption>
            <thead><tr><th scope="col">Talla</th><th scope="col" className="n">% provat</th><th scope="col" className="n">% comprat</th><th scope="col" className="n">% estoc ara</th><th scope="col" className="n">Proposta</th></tr></thead>
            <tbody>
              {c.talles.map((t) => (
                <tr key={t.talla}><td><b>{t.talla}</b></td><td className="n">{pct(t.pct_proves)}</td><td className="n">{pct(t.pct_compres)}</td><td className="n">{pct(t.pct_estoc)}</td><td className="n"><b>{pct(t.proposta_pct)}</b></td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="petit muted" style={{ padding: '8px 12px 12px', margin: 0 }}>Proposta = 70 % del que es compra + 30 % del que es prova, arrodonit a 5 punts. És un punt de partida per a la propera comanda, no una ordre.</p>
      </div>
    </div>
  );
}

// v0.11: els euros que es perden per no tenir la talla que demanen a la cabina.
function EurosPerduts({ v }: { v: VendesPerdudes }) {
  if (!v.peticions) return <div className="panell"><Buit titol="No s’ha perdut res per falta de talla">Cap petició de talla sense estoc en aquest període.</Buit></div>;
  return (
    <div className="reixa-2">
      <div className="panell">
        <p className="xifra-gran" style={{ margin: '0 0 4px', fontSize: 34, fontWeight: 700 }}>{eur(v.total_eur)}</p>
        <p className="petit muted" style={{ marginTop: 0 }}>{v.peticions} peticions de talles que no hi eren{v.per_setmana_eur != null && v.setmanes.length > 1 ? <> · uns <b>{eur(v.per_setmana_eur)}</b> per setmana</> : null}</p>
        <p>{v.text}</p>
        {v.setmanes.length > 1 && (
          <Columnes titol="Euros perduts per setmana" x={v.setmanes.map((s) => diaCurt(s.setmana))} nomEixX="Setmana que comença"
            series={[{ nom: 'Euros perduts', valors: v.setmanes.map((s) => s.eur) }]} unitat="eur" alcada={180} />
        )}
        <p className="petit muted" style={{ marginBottom: 0 }}>{v.metode}</p>
      </div>
      <div className="panell" style={{ padding: 0 }}>
        <div className="taula-wrap">
          <table>
            <caption className="sr-only">Euros perduts per talla que faltava</caption>
            <thead><tr><th scope="col">Peça i talla que faltava</th><th scope="col" className="n">Peticions</th><th scope="col" className="n">Preu</th><th scope="col" className="n">Conversió</th><th scope="col" className="n">Euros</th></tr></thead>
            <tbody>
              {v.per_variant.slice(0, 12).map((x) => (
                <tr key={x.gtin}>
                  <td><Link to={`/peces/${encodeURIComponent(x.model)}`}>{x.nom}</Link> <span className="muted">{x.color}</span> · <b>{x.talla}</b></td>
                  <td className="n">{x.peticions}</td><td className="n">{eur(x.preu)}</td>
                  <td className="n" title={x.font === 'model' ? 'Conversió del model' : x.font === 'categoria' ? 'Poques proves del model: conversió de la categoria' : 'Poques proves: conversió de la botiga'}>{pct(x.conversio)}{x.font !== 'model' ? '*' : ''}</td>
                  <td className="n"><b>{eur(x.eur)}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="petit muted" style={{ padding: '8px 12px 12px', margin: 0 }}>Amb asterisc, conversió de la categoria o de la botiga perquè el model té poques proves. Reposar primer les de dalt.</p>
      </div>
    </div>
  );
}

const NOM_VEREDICTE: Record<string, string> = { petit: 'Talla petit', gran: 'Talla gran', com_sempre: 'Talla com sempre' };

function BarraAjust({ m }: { m: AjustModel }) {
  const d = Math.max(1, m.decisives), mes = (m.una_mes / d) * 100, menys = (m.una_menys / d) * 100;
  return (
    <div aria-hidden="true" style={{ display: 'flex', height: 10, borderRadius: 5, overflow: 'hidden', background: 'var(--linia, #e5e3e1)', minWidth: 120 }}>
      <span style={{ width: `${menys}%`, background: 'var(--s2, #8C304B)' }} />
      <span style={{ width: `${100 - mes - menys}%` }} />
      <span style={{ width: `${mes}%`, background: 'var(--s1, #14457D)' }} />
    </div>
  );
}

// v0.11: si un model talla petit, gran o com sempre (sessions amb dues talles del mateix model i una de comprada).
function Ajust({ a }: { a: AjustTalla }) {
  if (!a.models.length) return <div className="panell"><Buit titol="Encara no hi ha dubtes de talla">Quan algú es provi dues talles del mateix model, aquí sabràs com talla.</Buit></div>;
  return (
    <div className="panell" style={{ padding: 0 }}>
      <p style={{ padding: '12px 12px 0', margin: 0 }}>{a.text}</p>
      <div className="taula-wrap">
        <table>
          <caption className="sr-only">Com talla cada model</caption>
          <thead><tr><th scope="col">Model</th><th scope="col">Veredicte</th><th scope="col" className="n">Sessions decisives</th><th scope="col">Es queden la més petita · la més gran</th><th scope="col" className="n">Motiu «talla» a la fitxa</th></tr></thead>
          <tbody>
            {a.models.map((m) => (
              <tr key={m.model}>
                <td><Link to={`/peces/${encodeURIComponent(m.model)}`}>{m.nom}</Link></td>
                <td>{m.veredicte ? <b>{NOM_VEREDICTE[m.veredicte]}</b> : <span className="muted">Poques dades</span>}</td>
                <td className="n">{m.decisives}{m.mostra_petita ? '*' : ''}</td>
                <td><div style={{ display: 'flex', alignItems: 'center', gap: 8 }}><span className="petit">{pct(m.pct_una_menys)}</span><BarraAjust m={m} /><span className="petit">{pct(m.pct_una_mes)}</span></div></td>
                <td className="n">{m.motiu_talla}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="petit muted" style={{ padding: '8px 12px 12px', margin: 0 }}>
        Sessió decisiva: dues talles del mateix model a la cabina i se n’ha comprat una. Si almenys el {pct(a.llindar)} es queda la més gran, talla petit; si es queda la més petita, talla gran.
        Amb asterisc, menys de {a.minim_decisives} sessions: encara no es diu res. Quan hi ha veredicte, la fitxa NFC ho explica al client (es pot desactivar a Fitxa NFC → Botons del client).
      </p>
    </div>
  );
}

export function Talles() {
  const { filtre, clau } = useFiltre();
  const q = useApi((s) => analitica.talles(filtre, s), [clau]);
  const qv = useApi((s) => analitica.vendesPerdudes(filtre, s), [clau]);
  const qa = useApi((s) => analitica.ajustTalla(filtre, s), [clau]);
  return (
    <>
      <TitolPagina titol="Talles">Quant perds per les talles que falten, com talla cada model, quines talles es proven i no es venen, i quina corba demanar la propera vegada.</TitolPagina>
      <Consulta q={q} esquelet={<Esquelet tipus="taula" />}>
        {(t) => (
          <>
            <Seccio titol="Euros perduts per falta de talla" subtitol="El que demanen a la cabina i no hi és, passat a euros.">
              <Consulta q={qv} esquelet={<Esquelet tipus="taula" />}>{(v) => <EurosPerduts v={v} />}</Consulta>
            </Seccio>
            <Seccio titol="Com talla cada model" subtitol="Quan es proven dues talles del mateix model, quina es queden.">
              <Consulta q={qa} esquelet={<Esquelet tipus="taula" />}>{(a) => <Ajust a={a} />}</Consulta>
            </Seccio>
            <Seccio titol="La talla que no quadra" subtitol="Talles que es venen molt menys que la resta de talles del mateix model.">
              {t.no_quadra.length ? (
                <ul className="llista-targetes">
                  {t.no_quadra.map((n) => (
                    <li key={`${n.model}-${n.talla}`} className="targeta accio-setmana">
                      <div className="targeta-cap"><h3>{n.nom} en {n.talla}</h3><Link to={`/peces/${encodeURIComponent(n.model)}`}>Veure la peça</Link></div>
                      <p style={{ margin: 0 }}>{n.text}</p>
                      <p className="petit muted" style={{ margin: 0 }}>Conversió de la {n.talla}: <b>{pct(n.conversio)}</b> · resta de talles: <b>{pct(n.conversio_resta_talles)}</b></p>
                    </li>
                  ))}
                </ul>
              ) : <div className="panell"><Buit titol="Cap talla fora de lloc">En aquest període, cap talla queda clarament per sota de les altres del seu model.</Buit></div>}
            </Seccio>
            <Seccio titol="Conversió per categoria i talla" subtitol={<>Com més fosc, més proves acaben en compra. Sota cada percentatge, el nombre de proves; amb asterisc, menys de {MOSTRA_MINIMA} (mostra petita).</>}>
              {t.taula.length ? (
                <div className="reixa-2">
                  <div className="panell"><Mapa taula={t.taula} sistema="lletres" /></div>
                  <div className="panell"><Mapa taula={t.taula} sistema="numeros" /></div>
                </div>
              ) : <div className="panell"><Buit titol="Encara no hi ha proves">Quan n’hi hagi, veuràs aquí la conversió de cada talla.</Buit></div>}
            </Seccio>
            <Seccio titol="Corba de talles proposada" subtitol="Per a cada model: percentatge de proves, de compres i d’estoc actual per talla, i la corba que en surt.">
              <Corbes corba={t.corba} />
            </Seccio>
          </>
        )}
      </Consulta>
    </>
  );
}
