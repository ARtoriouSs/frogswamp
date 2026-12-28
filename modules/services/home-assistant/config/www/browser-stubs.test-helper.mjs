// What the card files need from a browser to load in Node
globalThis.HTMLElement = class {};
globalThis.customElements = { whenDefined: () => new Promise(() => {}), get: () => true, define: () => {} };
globalThis.window = globalThis;
