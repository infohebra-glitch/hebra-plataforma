// Idiomas de la web. El castellano va en la raíz; catalán en /ca/ e inglés en /en/.
export const langs = ['es', 'ca', 'en'] as const;
export type Lang = (typeof langs)[number];
export const langName: Record<Lang, string> = { es: 'Español', ca: 'Català', en: 'English' };
export const langShort: Record<Lang, string> = { es: 'ES', ca: 'CA', en: 'EN' };

// Slugs traducidos: la clave es la ruta en castellano (la que usa todo el código); el valor, la del idioma.
// Las rutas antiguas (/ca/probador/…) redirigen con 301 desde vercel.json (tools/slugs-redirects.mjs lo comprueba).
export const slugs: Record<Exclude<Lang, 'es'>, Record<string, string>> = {
  ca: {
    '/probador/': '/emprovador/', '/ficha/': '/fitxa/', '/como-funciona/': '/com-funciona/', '/piloto/': '/pilot/',
    '/nosotros/': '/nosaltres/', '/contacto/': '/contacte/', '/marcas-sin-tienda/': '/marques-sense-botiga/',
    '/privacidad/': '/privacitat/', '/aviso-legal/': '/avis-legal/', '/cookies/': '/galetes/',
    '/privacidad-ficha/': '/privacitat-fitxa/', '/gracias/': '/gracies/',
  },
  en: {
    '/probador/': '/fitting-room/', '/origen/': '/origin/', '/ficha/': '/garment-page/', '/como-funciona/': '/how-it-works/',
    '/piloto/': '/pilot/', '/nosotros/': '/about/', '/contacto/': '/contact/', '/marcas-sin-tienda/': '/online-brands/',
    '/privacidad/': '/privacy/', '/aviso-legal/': '/legal-notice/', '/privacidad-ficha/': '/garment-page-privacy/',
    '/gracias/': '/thank-you/',
  },
};

/** Ruta de una página en un idioma: path('ca', '/probador/#x') → '/ca/emprovador/#x' */
export function path(lang: Lang, route = '/') {
  let r = route.startsWith('/') ? route : `/${route}`;
  if (lang === 'es') return r;
  const i = r.search(/[#?]/);
  const base = i < 0 ? r : r.slice(0, i);
  const rest = i < 0 ? '' : r.slice(i);
  r = (slugs[lang][base] ?? base) + rest;
  return `/${lang}${r}`;
}

/** Elige el texto del idioma: pick(lang, { es, ca, en }) */
export function pick<T>(lang: Lang, v: Record<Lang, T>): T {
  return v[lang];
}

export const contacts = [
  { name: 'Hebra', email: 'clientes@hebraia.com' },
];
// Clave pública de Web3Forms (web3forms.com, gratis). Vacía: el formulario abre el correo del visitante.
export const formKey = '435be49d-46fb-4fdf-aee1-dfc823cf9c9a';
export const mainEmail = 'clientes@hebraia.com';
// Perfils públics d'Hebra. Surten al peu i a les dades estructurades (sameAs): cada perfil que enllaça a hebraia.com
// i que hebraia.com enllaça reforça la identitat de la marca a Google. Buit = no es mostra.
export const social: { name: string; url: string }[] = [
  { name: 'LinkedIn', url: 'https://www.linkedin.com/company/145439149/' },
  { name: 'Instagram', url: 'https://www.instagram.com/hebra.trace/' },
  { name: 'TikTok', url: 'https://www.tiktok.com/@hebra.trace' },
].filter((s) => s.url);
// Estadístiques sense galetes: Vercel Web Analytics (gratuït al pla Hobby). S'ha d'activar al tauler de Vercel
// (projecte hebra-web → Analytics → Enable). false = no es carrega cap script i la privacitat diu que no n'hi ha.
export const analytics = true;
// Formulario de la newsletter en MailerLite (cuenta 2722998, grupo «Newsletter web hebraia.com»).
export const newsletterAction = 'https://assets.mailerlite.com/jsonp/2722998/forms/204389154466825680/subscribe';

export const ui = {
  es: {
    brands: 'Marcas', brandsSub: [['/probador/', 'Con tienda física'], ['/marcas-sin-tienda/', 'Sin tienda']],
    nav: [['/origen/', 'Origen'], ['/ficha/', 'La ficha'], ['/como-funciona/', 'Cómo funciona'], ['/piloto/', 'Piloto'], ['/nosotros/', 'Nosotros'], ['/blog/', 'Blog']],
    contact: 'Contacto',
    demo: 'Pedir una demo',
    demoHero: 'Quiero una demo', demoCta: 'Reservar media hora', demoInline: 'Verlo en mi tienda',
    menu: 'Menú',
    close: 'Cerrar',
    navMain: 'Principal', navFoot: 'Pie de página', langLabel: 'Idioma',
    home: 'Inicio',
    footClaim: 'La prenda ya sabe dónde ha estado. Hebra hace que la marca lo sepa.',
    pilot: 'El piloto', online: 'Para marcas sin tienda',
    newsletter: 'Newsletter',
    privacy: 'Privacidad',
    legal: 'Aviso legal',
    cookies: 'Cookies',
    fichaDemo: 'Ver una ficha de ejemplo',
    write: 'Escríbenos',
    base: 'Hebra, Barcelona.',
    ctaTitle: 'Hablemos de <em>tu marca.</em>',
    ctaText: 'En media hora te enseñamos la etiqueta, la ficha y los datos con prendas reales. Y vemos juntos por dónde empezar en tu tienda.',
    ctaSecondary: 'Ver la ficha',
    titleHome: 'Hebra · Lo que pasa dentro del probador',
  },
  ca: {
    brands: 'Marques', brandsSub: [['/probador/', 'Amb botiga física'], ['/marcas-sin-tienda/', 'Sense botiga']],
    nav: [['/origen/', 'Origen'], ['/ficha/', 'La fitxa'], ['/como-funciona/', 'Com funciona'], ['/piloto/', 'Pilot'], ['/nosotros/', 'Nosaltres'], ['/blog/', 'Blog']],
    contact: 'Contacte',
    demo: 'Demanar una demo',
    demoHero: 'Vull una demo', demoCta: 'Reservar mitja hora', demoInline: 'Veure-ho a la meva botiga',
    menu: 'Menú',
    close: 'Tancar',
    navMain: 'Principal', navFoot: 'Peu de pàgina', langLabel: 'Idioma',
    home: 'Inici',
    footClaim: 'La peça ja sap on ha estat. Hebra fa que la marca ho sàpiga.',
    pilot: 'El pilot', online: 'Per a marques sense botiga',
    newsletter: 'Newsletter',
    privacy: 'Privacitat',
    legal: 'Avís legal',
    cookies: 'Galetes',
    fichaDemo: 'Veure una fitxa d’exemple',
    write: 'Escriu-nos',
    base: 'Hebra, Barcelona.',
    ctaTitle: 'Parlem de <em>la teva marca.</em>',
    ctaText: 'En mitja hora t’ensenyem l’etiqueta, la fitxa i les dades amb peces reals. I veiem junts per on començar a la teva botiga.',
    ctaSecondary: 'Veure la fitxa',
    titleHome: 'Hebra · El que passa dins l’emprovador',
  },
  en: {
    brands: 'Brands', brandsSub: [['/probador/', 'With physical stores'], ['/marcas-sin-tienda/', 'Without a store']],
    nav: [['/origen/', 'Origin'], ['/ficha/', 'The garment page'], ['/como-funciona/', 'How it works'], ['/piloto/', 'Pilot'], ['/nosotros/', 'About'], ['/blog/', 'Blog']],
    contact: 'Contact',
    demo: 'Book a demo',
    demoHero: 'Get a demo', demoCta: 'Book half an hour', demoInline: 'See it in my store',
    menu: 'Menu',
    close: 'Close',
    navMain: 'Main', navFoot: 'Footer', langLabel: 'Language',
    home: 'Home',
    footClaim: 'The garment already knows where it has been. Hebra lets the brand know too.',
    pilot: 'The pilot', online: 'For brands without a store',
    newsletter: 'Newsletter',
    privacy: 'Privacy',
    legal: 'Legal notice',
    cookies: 'Cookies',
    fichaDemo: 'See an example garment page',
    write: 'Write to us',
    base: 'Hebra, Barcelona.',
    ctaTitle: 'Let’s talk about <em>your brand.</em>',
    ctaText: 'In half an hour we show you the tag, the garment page and the data with real garments. Then we work out together where to start in your store.',
    ctaSecondary: 'See the garment page',
    titleHome: 'Hebra · What happens inside the fitting room',
  },
} satisfies Record<Lang, Record<string, unknown>>;
