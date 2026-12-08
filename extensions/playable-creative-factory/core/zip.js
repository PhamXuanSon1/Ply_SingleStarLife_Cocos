'use strict';
/*
 * Đọc file zip tối giản (không cần thư viện): liệt kê entry từ central directory và giải nén entry (store / deflate).
 * Nguồn có thể là đường dẫn file (đọc theo đoạn, không nạp cả file) hoặc Buffer. Hỗ trợ ZIP64 cơ bản (khi đọc).
 * Ghi zip (`rewrite`): chép nguyên dữ liệu đã nén của entry không đổi, chỉ nén lại entry được sửa (build hàng loạt).
 */
const fs = require('fs');
const zlib = require('zlib');

function source(src) {
    if (Buffer.isBuffer(src)) return { size: src.length, read: (pos, len) => src.subarray(pos, pos + len), close() {} };
    const fd = fs.openSync(src, 'r');
    const size = fs.fstatSync(fd).size;
    return {
        size,
        read(pos, len) {
            const b = Buffer.alloc(Math.max(0, Math.min(len, size - pos)));
            fs.readSync(fd, b, 0, b.length, pos);
            return b;
        },
        close() { try { fs.closeSync(fd); } catch (e) { /* bỏ qua */ } },
    };
}

function u64(b, o) { return b.readUInt32LE(o) + b.readUInt32LE(o + 4) * 0x100000000; }

/** @returns {{name:string, method:number, csize:number, size:number, offset:number}[]} */
function listEntries(s) {
    const tailLen = Math.min(s.size, 65557);
    const tail = s.read(s.size - tailLen, tailLen);
    let e = -1;
    for (let i = tail.length - 22; i >= 0; i--) if (tail.readUInt32LE(i) === 0x06054b50) { e = i; break; }
    if (e < 0) throw new Error('không phải file zip (không thấy end of central directory)');
    let count = tail.readUInt16LE(e + 10), cdSize = tail.readUInt32LE(e + 12), cdOff = tail.readUInt32LE(e + 16);
    if (cdOff === 0xffffffff || count === 0xffff) {
        // ZIP64: locator nằm ngay trước EOCD
        const loc = e - 20;
        if (loc >= 0 && tail.readUInt32LE(loc) === 0x07064b50) {
            const rec = s.read(u64(tail, loc + 8), 56);
            if (rec.readUInt32LE(0) === 0x06064b50) { count = u64(rec, 32); cdSize = u64(rec, 40); cdOff = u64(rec, 48); }
        }
    }
    const cd = s.read(cdOff, cdSize);
    const out = [];
    let p = 0;
    for (let n = 0; n < count && p + 46 <= cd.length; n++) {
        if (cd.readUInt32LE(p) !== 0x02014b50) break;
        const method = cd.readUInt16LE(p + 10);
        const crc = cd.readUInt32LE(p + 16);
        let csize = cd.readUInt32LE(p + 20), size = cd.readUInt32LE(p + 24);
        const nl = cd.readUInt16LE(p + 28), xl = cd.readUInt16LE(p + 30), cl = cd.readUInt16LE(p + 32);
        let offset = cd.readUInt32LE(p + 42);
        const name = cd.toString('utf8', p + 46, p + 46 + nl);
        // extra ZIP64 (id 1)
        let x = p + 46 + nl;
        const xe = x + xl;
        while (x + 4 <= xe) {
            const id = cd.readUInt16LE(x), len = cd.readUInt16LE(x + 2);
            if (id === 1) {
                let q = x + 4;
                if (size === 0xffffffff) { size = u64(cd, q); q += 8; }
                if (csize === 0xffffffff) { csize = u64(cd, q); q += 8; }
                if (offset === 0xffffffff) { offset = u64(cd, q); }
            }
            x += 4 + len;
        }
        out.push({ name, method, csize, size, offset, crc });
        p = xe + cl;
    }
    return out;
}

function rawData(s, ent) {
    const h = s.read(ent.offset, 30);
    if (h.readUInt32LE(0) !== 0x04034b50) throw new Error('local header hỏng: ' + ent.name);
    const start = ent.offset + 30 + h.readUInt16LE(26) + h.readUInt16LE(28);
    return s.read(start, ent.csize);
}

function readEntry(s, ent) {
    const data = rawData(s, ent);
    if (ent.method === 0) return Buffer.from(data);
    if (ent.method === 8) return zlib.inflateRawSync(data);
    throw new Error('nén kiểu ' + ent.method + ' chưa hỗ trợ: ' + ent.name);
}

/** Liệt kê entry của file zip / Buffer zip. */
function list(src) {
    const s = source(src);
    try { return listEntries(s); } finally { s.close(); }
}

/** Đọc một entry theo tên (hoặc hàm lọc). Trả về Buffer hoặc null. */
function read(src, pick) {
    const s = source(src);
    try {
        const ents = listEntries(s);
        const ent = typeof pick === 'function' ? ents.find(pick) : ents.find((e) => e.name === pick);
        return ent ? readEntry(s, ent) : null;
    } finally { s.close(); }
}

/** Giải nén mọi entry (giới hạn tổng dung lượng). cb(name, buffer). */
function each(src, cb, maxBytes = 1.5e9) {
    const s = source(src);
    try {
        let total = 0;
        for (const ent of listEntries(s)) {
            if (ent.name.endsWith('/')) continue;
            total += ent.size;
            if (total > maxBytes) throw new Error('zip quá lớn để giải nén');
            cb(ent.name, readEntry(s, ent));
        }
    } finally { s.close(); }
}

let CRC_TABLE = null;
function crc32(buf) {
    if (!CRC_TABLE) {
        CRC_TABLE = new Int32Array(256);
        for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; CRC_TABLE[n] = c; }
    }
    let c = -1;
    for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
    return (c ^ -1) >>> 0;
}

/** Giờ DOS (cho header zip). */
function dosTime(d) {
    return {
        time: (d.getHours() << 11) | (d.getMinutes() << 5) | Math.floor(d.getSeconds() / 2),
        date: ((Math.max(1980, d.getFullYear()) - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate(),
    };
}

/**
 * Ghi lại file zip `src` thành `dst`, sửa nội dung entry bằng edit(name, () => Buffer) → Buffer mới | null (giữ nguyên).
 * Entry không đổi được chép nguyên dữ liệu đã nén (nhanh, giống hệt bản gốc). Trả về số entry đã sửa.
 * Không ghi ZIP64 (playable chỉ vài MB).
 */
function rewrite(src, dst, edit) {
    const s = source(src);
    const parts = [], central = [];
    let offset = 0, changed = 0;
    const now = dosTime(new Date());
    try {
        for (const ent of listEntries(s)) {
            let raw = rawData(s, ent), method = ent.method, crc = ent.crc, size = ent.size;
            const next = ent.name.endsWith('/') ? null : edit(ent.name, () => readEntry(s, ent));
            if (next) {
                changed++;
                crc = crc32(next); size = next.length;
                const def = zlib.deflateRawSync(next, { level: 9 });
                if (def.length < next.length) { raw = def; method = 8; } else { raw = next; method = 0; }
            } else raw = Buffer.from(raw);
            if (offset + raw.length > 0xfffffff0) throw new Error('zip quá lớn (cần ZIP64)');
            const name = Buffer.from(ent.name, 'utf8');
            const lh = Buffer.alloc(30);
            lh.writeUInt32LE(0x04034b50, 0); lh.writeUInt16LE(20, 4); lh.writeUInt16LE(0x0800, 6); lh.writeUInt16LE(method, 8);
            lh.writeUInt16LE(now.time, 10); lh.writeUInt16LE(now.date, 12); lh.writeUInt32LE(crc, 14);
            lh.writeUInt32LE(raw.length, 18); lh.writeUInt32LE(size, 22); lh.writeUInt16LE(name.length, 26); lh.writeUInt16LE(0, 28);
            const ch = Buffer.alloc(46);
            ch.writeUInt32LE(0x02014b50, 0); ch.writeUInt16LE(20, 4); ch.writeUInt16LE(20, 6); ch.writeUInt16LE(0x0800, 8); ch.writeUInt16LE(method, 10);
            ch.writeUInt16LE(now.time, 12); ch.writeUInt16LE(now.date, 14); ch.writeUInt32LE(crc, 16);
            ch.writeUInt32LE(raw.length, 20); ch.writeUInt32LE(size, 24); ch.writeUInt16LE(name.length, 28);
            ch.writeUInt32LE(ent.name.endsWith('/') ? 0x10 : 0, 38); ch.writeUInt32LE(offset, 42);
            parts.push(lh, name, raw);
            central.push(ch, name);
            offset += 30 + name.length + raw.length;
        }
    } finally { s.close(); }
    const cd = Buffer.concat(central);
    const end = Buffer.alloc(22);
    const count = central.length / 2;
    end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(count, 8); end.writeUInt16LE(count, 10);
    end.writeUInt32LE(cd.length, 12); end.writeUInt32LE(offset, 16);
    fs.writeFileSync(dst, Buffer.concat([...parts, cd, end]));
    return changed;
}

module.exports = { list, read, each, rewrite, crc32 };
