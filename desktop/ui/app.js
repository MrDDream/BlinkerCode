// BlinkerCode, client de bureau. Même code que l'interface web (static/), avec un autre cadre : voir tools/assemble.py.
import './ui/core.js';
import './ui/window.js';
import './ui/shell.js';
import './ui/router.js';
import './ui/desk-links.js';
import { boot } from './ui/pair.js';

boot();
