/* Appearance stays local to Vehicle Console; no LIVI or phone styling changes. */
'use strict';
const CONSOLE_THEMES = [
  {id:'renaultsport',name:'R.S. Monitor',detail:'Orange pixel lettering · outlined bars · black display',swatch:['#090604','#ff651a','#ff651a']},
  {id:'renault-lcd',name:'Renault LCD',detail:'Orange backlight · dark segments · charcoal bezel',swatch:['#ec982d','#291b09','#222321']},
  {id:'renault-night',name:'Renault Night',detail:'Amber matrix · dim LCD · charcoal bezel',swatch:['#151309','#ed9c36','#222321']},
  {id:'arduino',name:'Arduino',detail:'Teal instruments · clean type · soft controls',swatch:['#09252c','#6de3df','#173941']},
  {id:'rally',name:'Rally',detail:'Red accents · white numbers · dark instruments',swatch:['#141519','#f2f0ed','#e85648']},
  {id:'ice',name:'Ice',detail:'Cool blue · high contrast · night display',swatch:['#0c1927','#addefb','#204466']},
  {id:'dark',name:'Classic Amber',detail:'Original orange text on a warm dark background',swatch:['#130b05','#ffb047','#794918']},
  {id:'light',name:'Classic Backlight',detail:'Original flat amber panel',swatch:['#f5a138','#281304','#9c5b15']},
];
const DEFAULT_CONSOLE_THEME = 'renault-lcd';
function consoleTheme(id){return CONSOLE_THEMES.find(theme=>theme.id===id);}
