const P = require('../web/planmake.js'), F = require('./data/read5.js'), fs = require('fs');
const { plan, note } = P.make('전주학생교육문화관 본관', [{ name: '본관', width: 60, floors: F }]);
fs.writeFileSync(process.argv[2] || '/tmp/plan5.json', JSON.stringify(plan));
console.log(note, '출입구', plan.buildings[0].doors);
for (const f of plan.buildings[0].floors) { const b = P.box(f.rooms.flatMap(r => r.pts)); console.log(f.name, f.rooms.length + '실', '가로', (b[2] - b[0]).toFixed(1), '계단', f.rooms.filter(r => /계단/.test(r.name)).map(r => P.cen(r.pts).map(v => v.toFixed(1)).join(',')).join(' / ')); }
