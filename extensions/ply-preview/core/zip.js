'use strict';
/*
 * Đọc file zip tối thiểu (không cần package ngoài): đọc central directory, giải nén từng entry
 * bằng zlib.inflateRawSync. Đủ cho output playable (vài MB, không zip64, không mã hoá).
 */
const fs = require('fs');
const zlib = require('zlib');

const cache = new Map(); // đường dẫn tuyệt đối -> { mtimeMs, size, entries: Map(tên -> entry) }

/** Đọc central directory. readAt(len, pos) trả Buffer: dùng chung cho zip trên đĩa và zip trong bộ nhớ. */
function parseCentral(size, readAt) {
    const tailLen = Math.min(size, 22 + 65535);
    const tail = readAt(tailLen, size - tailLen);
    let eocd = -1;
    for (let i = tailLen - 22; i >= 0; i--) {
        if (tail.readUInt32LE(i) === 0x06054b50) { eocd = i; break; }
    }
    if (eocd < 0) throw new Error('Không phải file zip hợp lệ');
    const count = tail.readUInt16LE(eocd + 10);
    const cdSize = tail.readUInt32LE(eocd + 12);
    const cdOffset = tail.readUInt32LE(eocd + 16);
    if (cdOffset === 0xffffffff || count === 0xffff) throw new Error('Zip64 chưa được hỗ trợ');
    if (cdOffset + cdSize > size) throw new Error('Zip hỏng (central directory vượt kích thước file)');

    const cd = readAt(cdSize, cdOffset);
    const entries = new Map();
    let p = 0;
    for (let i = 0; i < count && p + 46 <= cd.length; i++) {
        if (cd.readUInt32LE(p) !== 0x02014b50) break;
        const flags = cd.readUInt16LE(p + 8);
        const method = cd.readUInt16LE(p + 10);
        const compSize = cd.readUInt32LE(p + 20);
        const usize = cd.readUInt32LE(p + 24);
        const nameLen = cd.readUInt16LE(p + 28);
        const extraLen = cd.readUInt16LE(p + 30);
        const commentLen = cd.readUInt16LE(p + 32);
        const offset = cd.readUInt32LE(p + 42);
        const raw = cd.subarray(p + 46, p + 46 + nameLen);
        const name = ((flags & 0x800) ? raw.toString('utf8') : raw.toString('latin1')).split(String.fromCharCode(92)).join('/');
        if (!name.endsWith('/')) entries.set(name, { name, method, compSize, size: usize, offset, flags });
        p += 46 + nameLen + extraLen + commentLen;
    }
    return entries;
}

function readCentral(file) {
    const st = fs.statSync(file);
    const hit = cache.get(file);
    if (hit && hit.mtimeMs === st.mtimeMs && hit.size === st.size) return hit;
    const fd = fs.openSync(file, 'r');
    try {
        const entries = parseCentral(st.size, (len, pos) => { const b = Buffer.alloc(len); fs.readSync(fd, b, 0, len, pos); return b; });
        const res = { mtimeMs: st.mtimeMs, size: st.size, entries };
        cache.set(file, res);
        return res;
    } finally {
        fs.closeSync(fd);
    }
}

/** Danh sách entry của zip đang nằm trong bộ nhớ (ví dụ zip nhúng trong HTML) */
function listBuffer(buf) {
    return parseCentral(buf.length, (len, pos) => buf.subarray(pos, pos + len));
}

function readEntry(file, entry) {
    if (entry.flags & 1) throw new Error('Entry zip có mã hoá: ' + entry.name);
    const fd = fs.openSync(file, 'r');
    try {
        const lh = Buffer.alloc(30);
        fs.readSync(fd, lh, 0, 30, entry.offset);
        if (lh.readUInt32LE(0) !== 0x04034b50) throw new Error('Local header hỏng: ' + entry.name);
        const start = entry.offset + 30 + lh.readUInt16LE(26) + lh.readUInt16LE(28);
        const data = Buffer.alloc(entry.compSize);
        fs.readSync(fd, data, 0, entry.compSize, start);
        if (entry.method === 0) return data;
        if (entry.method === 8) return zlib.inflateRawSync(data, { maxOutputLength: Math.max(1, entry.size) + 1 });
        throw new Error('Kiểu nén chưa hỗ trợ (' + entry.method + '): ' + entry.name);
    } finally {
        fs.closeSync(fd);
    }
}

/** Bản bất đồng bộ của readCentral: đọc song song được nhiều zip trên ổ mạng mà không chặn server */
async function readCentralAsync(file) {
    const fh = await fs.promises.open(file, 'r');
    try {
        const st = await fh.stat();
        const tailLen = Math.min(st.size, 22 + 65535);
        const tail = Buffer.alloc(tailLen);
        await fh.read(tail, 0, tailLen, st.size - tailLen);
        let eocd = -1;
        for (let i = tailLen - 22; i >= 0; i--) { if (tail.readUInt32LE(i) === 0x06054b50) { eocd = i; break; } }
        if (eocd < 0) throw new Error('Không phải file zip hợp lệ');
        const cdSize = tail.readUInt32LE(eocd + 12);
        const cdOffset = tail.readUInt32LE(eocd + 16);
        if (cdOffset === 0xffffffff || cdOffset + cdSize > st.size) throw new Error('Zip64 hoặc zip hỏng');
        const cd = Buffer.alloc(cdSize);
        await fh.read(cd, 0, cdSize, cdOffset);
        const entries = parseCentral(st.size, (len, pos) => (pos === st.size - tailLen && len === tailLen ? tail : cd));
        return { mtimeMs: st.mtimeMs, size: st.size, entries };
    } finally {
        await fh.close();
    }
}

module.exports = { readCentral, readEntry, listBuffer, readCentralAsync };
