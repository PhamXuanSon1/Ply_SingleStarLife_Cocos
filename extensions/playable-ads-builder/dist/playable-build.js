"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.buildPlayableAds = buildPlayableAds;
const path = __importStar(require("path"));
const os = __importStar(require("os"));
const fs = __importStar(require("fs-extra"));
// @ts-ignore - no published types for this package version in this project's setup
const html_minifier_1 = require("html-minifier");
const channels_1 = require("./channels");
const packager_1 = require("./packager");
const build_engine_1 = require("./build-engine");
function getExtensionVersion() {
    try {
        return require(path.join(__dirname, '..', 'package.json')).version || '1.0.0';
    }
    catch {
        return '1.0.0';
    }
}
async function readSourceFiles(webMobileDir) {
    const [htmlContent, styleContent, base122Decode, jszipMin, launcher, importMapContent] = await Promise.all([
        fs.readFile(path.join(webMobileDir, 'index.html'), 'utf-8'),
        fs.readFile(path.join(webMobileDir, 'style.css'), 'utf-8'),
        fs.readFile(path.join((0, build_engine_1.getPlayableEnginePath)(), 'base122-decode.min.js'), 'utf-8'),
        fs.readFile(path.join((0, build_engine_1.getPlayableEnginePath)(), 'jszip.min.js'), 'utf-8'),
        fs.readFile(path.join((0, build_engine_1.getPlayableEnginePath)(), 'launcher.js'), 'utf-8'),
        fs.readFile(path.join(webMobileDir, 'src', 'import-map.json'), 'utf-8').catch(() => ''),
    ]);
    return {
        htmlContent,
        styleContent,
        jszipContent: base122Decode + '\n' + jszipMin,
        launcherContent: launcher,
        importMapContent,
    };
}
const POLYFILLS_TAG = '<script src="src/polyfills.bundle.js" charset="utf-8"> </script>';
/**
 * Thay một chuỗi cố định trong index.html; không tìm thấy thì dừng build với lỗi rõ ràng.
 * Trước đây dùng String.replace trần: template đổi (MD5 Cache bật, tắt hết Polyfills, build-templates riêng...)
 * thì file HTML xuất ra im lặng thiếu payload mà build vẫn báo thành công.
 */
function replaceRequired(html, target, replacement, hint) {
    if (!html.includes(target)) {
        throw new Error(`index.html không có "${target}". ${hint}`);
    }
    return html.replace(target, replacement);
}
/** Patch index.html Cocos 3.x (system.bundle.js/import-map.json) thành shell nhúng launcher, dùng chung cho mọi kênh */
function patchBaseHtml(src, cocosVersion, extVersion) {
    const launcherInit = `window.__BINGO_VERSION__="${extVersion}";window.__COCOS_VERSION__="${cocosVersion}";${src.launcherContent}`;
    const md5Hint = 'Tắt MD5 Cache trong Build panel và không dùng build-templates/web-mobile/index.ejs riêng.';
    let html = src.htmlContent
        .replace('<link rel="stylesheet" type="text/css" href="style.css"/>', () => `<style>${src.styleContent}</style>`)
        .replace('<link rel="icon" href="favicon.ico"/>', () => '');
    html = replaceRequired(html, '<script src="src/system.bundle.js" charset="utf-8"> </script>', () => '', md5Hint);
    html = replaceRequired(html, '<script src="src/import-map.json" type="systemjs-importmap" charset="utf-8"> </script>', () => src.importMapContent
        ? `<script type="systemjs-importmap">${src.importMapContent}</script>\n<script>${src.jszipContent}</script>`
        : `<script>${src.jszipContent}</script>`, md5Hint);
    html = replaceRequired(html, `System.import('./index.js').catch(function(err) { console.error(err); })`, () => launcherInit, md5Hint);
    // Payload zip.js được chèn vào đúng vị trí thẻ polyfills; thẻ này chỉ có khi Build → Polyfills bật ít nhất một mục.
    if (!html.includes(POLYFILLS_TAG)) {
        throw new Error(`index.html không có "${POLYFILLS_TAG}": bật Build → Polyfills → Async Functions (mặc định bật) rồi build lại.`);
    }
    return html;
}
/**
 * Kenh KHONG duoc chen "<base href="https://localhost/">" gia - xac nhan bang 1 file mau TikTok
 * (kenh "woodout") da tung up thanh cong that su: file do hoan toan khong co base href. Facebook/
 * Google/Mintegral da biet ro tu truoc (validator quet tinh URL "ben ngoai"); TikTok/OceanEngine/
 * Pangle them vao day cung vi ly do tuong tu - rat co the day moi la nguyen nhan that cua loi
 * "Khong tim thay SDK TikTok JS" (KHONG phai do SDK dung link ngoai - file mau van dung link ngoai
 * binh thuong va van upload duoc, nen khong can nhung inline SDK nhu truoc).
 * AppLovin tu choi v41 ("The html file makes external requests") chi vi base href nay. IronSource/
 * Unity/Moloco van giu base href nhu cu.
 */
const NO_BASE_HREF_CHANNELS = [channels_1.CHANNEL.Facebook, channels_1.CHANNEL.Google, channels_1.CHANNEL.Mintegral, channels_1.CHANNEL.TikTok, channels_1.CHANNEL.OceanEngine, channels_1.CHANNEL.Pangle,
    channels_1.CHANNEL.AppLovin];
/** Rieng nhom nay dong goi zip.js thanh FILE RIENG trong zip thay vi nhung inline (xem packager.ts writeChannelSpecificFiles). */
const EXTERNAL_ZIP_JS_CHANNELS = [channels_1.CHANNEL.Facebook, channels_1.CHANNEL.Google, channels_1.CHANNEL.Mintegral];
async function buildChannelHtml(baseHtml, channel, product, zipJsContent) {
    let html = baseHtml;
    const apiText = (0, channels_1.getChannelApiText)(channel, product);
    if (apiText) {
        html = html.replace('</head>', () => `${apiText}</head>`);
    }
    if (!NO_BASE_HREF_CHANNELS.includes(channel)) {
        html = html.replace('<head>', () => '<head>\n<base href="https://localhost/">');
    }
    html = replaceRequired(html, POLYFILLS_TAG, () => EXTERNAL_ZIP_JS_CHANNELS.includes(channel)
        ? '<script src="zip.js" type="text/javascript"></script>'
        : `<script>${zipJsContent}</script>`, 'Bật Build → Polyfills → Async Functions rồi build lại.');
    const specific = (0, channels_1.getChannelSpecificScript)(channel);
    if (specific.scriptContent) {
        html = html.replace(specific.replaceTarget, () => `${specific.scriptContent}\n${specific.replaceTarget}`);
    }
    return (0, html_minifier_1.minify)(html, { collapseWhitespace: true, removeComments: true, minifyJS: false, minifyCSS: true });
}
/**
 * Đóng gói playable ad cho toàn bộ kênh đã chọn, ngay trong build pipeline của Cocos Creator -
 * không cần mở PlayableBuilder rời nữa.
 * @param webMobileDir  Thư mục output "web-mobile" Cocos vừa build xong (result.dest)
 * @param cocosVersion  Phiên bản engine Cocos đang dùng (result.settings.CocosEngine)
 */
async function buildPlayableAds(webMobileDir, cocosVersion, options, onProgress) {
    if (options.channels.length === 0 && !options.video) {
        console.warn('[playable-ads-builder] Chưa chọn kênh nào, bỏ qua đóng gói playable ad.');
        return [];
    }
    (0, packager_1.resetProcessedFiles)();
    await fs.ensureDir(options.outputPath);
    const tempDir = path.join(os.tmpdir(), 'playable-ads-builder-workplace', String(Date.now()));
    await fs.ensureDir(tempDir);
    try {
        const source = await readSourceFiles(webMobileDir);
        const extVersion = getExtensionVersion();
        const baseHtml = patchBaseHtml(source, cocosVersion, extVersion);
        const collected = await (0, build_engine_1.collectWebMobileFiles)(webMobileDir, options.compression, options.audio, tempDir);
        onProgress?.('processFiles', 1, 1);
        // Video dùng lại zip.js của Unity -> cần sinh Unity dù chưa tick chip Unity
        const zipChannels = options.video && !options.channels.includes(channels_1.CHANNEL.Unity)
            ? [...options.channels, channels_1.CHANNEL.Unity]
            : options.channels;
        await (0, build_engine_1.generateChannelZipJs)(collected, zipChannels, options.product, tempDir, (current, total) => onProgress?.('generateZip', current, total));
        await (0, packager_1.ensureDirectoryExists)(options.outputPath);
        let done = 0;
        for (const channel of options.channels) {
            const zipJsContent = await fs.readFile(path.join(tempDir, `${channel}.zip.js`), 'utf-8');
            const html = await buildChannelHtml(baseHtml, channel, options.product, zipJsContent);
            const fileName = (0, packager_1.generateFileName)(`{channel}_${options.product.name}`, channel);
            await (0, packager_1.processChannelFiles)(channel, fileName, options.outputPath, html, zipJsContent, options.product);
            done++;
            onProgress?.('buildHtml', done, options.channels.length);
        }
        if (options.video) {
            const zipJsContent = await fs.readFile(path.join(tempDir, `${channels_1.CHANNEL.Unity}.zip.js`), 'utf-8');
            const html = await buildChannelHtml(baseHtml.replace('</head>', () => `${channels_1.VIDEO_SCRIPT}</head>`), channels_1.CHANNEL.Unity, options.product, zipJsContent);
            const fileName = `${channels_1.VIDEO}_${options.product.name}.html`;
            await (0, packager_1.processChannelFiles)(channels_1.CHANNEL.Unity, fileName, options.outputPath, html, zipJsContent, options.product);
        }
        return (0, packager_1.getProcessedFiles)();
    }
    finally {
        await fs.remove(tempDir).catch(() => undefined);
    }
}
