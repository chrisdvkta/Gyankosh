# Web interface

A static Next.js site in English and Nepali. `npm run build` writes it to `out/`, and the Python server serves that
folder on the same port as the API. Node is needed only to build. The built pages make no requests to the internet.

```bash
npm ci
npm run build       # writes out/
npm run dev         # development, forwards /api to API_URL (default http://127.0.0.1:8000)
npm run lint
npm run typecheck
npm test            # needs Node 22.18 or newer
```

## Add a language

Copy `src/locales/en.json`, translate it, and add one line to `src/locales/index.ts`. The tests check that every
language has the same keys. Fonts are in `src/app/globals.css`; add one there if the script needs it.

## Add an import source

Nothing to do here: the import form is built from `GET /api/config`. To translate a source, add the optional keys
`source.<id>.description`, `source.<id>.<param>.label` and `source.<id>.<param>.help` to the language files.

## Licences

`src/components/react-bits/` is copied from [React Bits](https://reactbits.dev) and is **not** under this project's MIT
licence. It is MIT with the Commons Clause: free to use inside an application, but the components may not be sold,
sublicensed or redistributed on their own. See `LICENSE.md` in that folder. Notices for everything shipped in the page
are in `public/licenses/`.
