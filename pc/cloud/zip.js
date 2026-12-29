// 자료 묶음(zip) 만들기·풀기. PC 설치판의 자료 묶음과 같은 모양이라 서로 이어받을 수 있다.
const Zip = (() => {
  const T = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ n >>> 1 : n >>> 1; return n; });
  const crc = b => { let c = ~0; for (const x of b) c = T[(c ^ x) & 255] ^ c >>> 8; return ~c >>> 0; };
  const rec = (...L) => { const n = L.reduce((a, [s]) => a + s, 0), b = new Uint8Array(n), v = new DataView(b.buffer); let o = 0; for (const [s, x] of L) { s === 2 ? v.setUint16(o, x, true) : v.setUint32(o, x, true); o += s; } return b; };
  function make(files) {   // [[이름, Uint8Array]] → Blob
    const out = [], dir = []; let at = 0;
    for (const [n, b] of files) { const nm = new TextEncoder().encode(n), c = crc(b), common = [[2, 20], [2, 0x800], [2, 0], [2, 0], [2, 0x21], [4, c], [4, b.length], [4, b.length], [2, nm.length], [2, 0]];
      const h = rec([4, 0x04034b50], ...common); out.push(h, nm, b); dir.push(rec([4, 0x02014b50], [2, 20], ...common, [2, 0], [2, 0], [2, 0], [4, 0], [4, at]), nm); at += h.length + nm.length + b.length; }
    const sz = dir.reduce((a, x) => a + x.length, 0); return new Blob([...out, ...dir, rec([4, 0x06054b50], [2, 0], [2, 0], [2, files.length], [2, files.length], [4, sz], [4, at], [2, 0])], { type: 'application/zip' });
  }
  async function open(blob) {   // → Map(이름 → 풀어 주는 함수)
    const tail = new Uint8Array(await blob.slice(Math.max(0, blob.size - 66000)).arrayBuffer()), tv = new DataView(tail.buffer); let e = tail.length - 22; while (e >= 0 && tv.getUint32(e, true) !== 0x06054b50) e--; if (e < 0) throw new Error('자료 묶음(zip)이 아닙니다');
    const sz = tv.getUint32(e + 12, true), off = tv.getUint32(e + 16, true), d = new Uint8Array(await blob.slice(off, off + sz).arrayBuffer()), v = new DataView(d.buffer), m = new Map();
    for (let p = 0; p + 46 <= d.length && v.getUint32(p, true) === 0x02014b50;) { const how = v.getUint16(p + 10, true), cs = v.getUint32(p + 20, true), nl = v.getUint16(p + 28, true), at = v.getUint32(p + 42, true), name = new TextDecoder().decode(d.subarray(p + 46, p + 46 + nl)); p += 46 + nl + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
      m.set(name, async () => { const h = new DataView(await blob.slice(at, at + 30).arrayBuffer()), s = at + 30 + h.getUint16(26, true) + h.getUint16(28, true), part = blob.slice(s, s + cs); return new Uint8Array(await new Response(how === 8 ? part.stream().pipeThrough(new DecompressionStream('deflate-raw')) : part).arrayBuffer()); }); }
    return m;
  }
  return { make, open };
})();
