import * as path from 'path';
import * as os from 'os';
import * as fs from 'fs-extra';
// @ts-ignore - no published types for this package version in this project's setup
import { minify } from 'html-minifier';
import { CHANNEL, IProductInfo, getChannelApiText, getChannelSpecificScript, VIDEO, VIDEO_SCRIPT } from './channels';
import { generateFileName, processChannelFiles, resetProcessedFiles, getProcessedFiles, ensureDirectoryExists } from './packager';
import { collectWebMobileFiles, generateChannelZipJs, getPlayableEnginePath, ICompressionOptions, IAudioOptions } from './build-engine';

export interface IPlayableBuildOptions {
    product: IProductInfo;
    channels: CHANNEL[];
    /** Thêm 1 bản Video (copy bản Unity) chạy chế độ quay video (window.checkVideo -> BuildVideoHelper) */
    video?: boolean;
    outputPath: string;
    compression: ICompressionOptions;
    audio: IAudioOptions;
}

function getExtensionVersion(): string {
    try {
        return require(path.join(__dirname, '..', 'package.json')).version || '1.0.0';
    } catch {
        return '1.0.0';
    }
}

async function readSourceFiles(webMobileDir: string) {
    const [htmlContent, styleContent, base122Decode, jszipMin, launcher, importMapContent] = await Promise.all([
        fs.readFile(path.join(webMobileDir, 'index.html'), 'utf-8'),
        fs.readFile(path.join(webMobileDir, 'style.css'), 'utf-8'),
        fs.readFile(path.join(getPlayableEnginePath(), 'base122-decode.min.js'), 'utf-8'),
        fs.readFile(path.join(getPlayableEnginePath(), 'jszip.min.js'), 'utf-8'),
        fs.readFile(path.join(getPlayableEnginePath(), 'launcher.js'), 'utf-8'),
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
function replaceRequired(html: string, target: string, replacement: () => string, hint: string): string {
    if (!html.includes(target)) {
        throw new Error(`index.html không có "${target}". ${hint}`);
    }
    return html.replace(target, replacement);
}

/** Patch index.html Cocos 3.x (system.bundle.js/import-map.json) thành shell nhúng launcher, dùng chung cho mọi kênh */
function patchBaseHtml(src: { htmlContent: string; styleContent: string; jszipContent: string; launcherContent: string; importMapContent: string }, cocosVersion: string, extVersion: string): string {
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
const NO_BASE_HREF_CHANNELS: CHANNEL[] = [CHANNEL.Facebook, CHANNEL.Google, CHANNEL.Mintegral, CHANNEL.TikTok, CHANNEL.OceanEngine, CHANNEL.Pangle,
    CHANNEL.AppLovin];
/** Rieng nhom nay dong goi zip.js thanh FILE RIENG trong zip thay vi nhung inline (xem packager.ts writeChannelSpecificFiles). */
const EXTERNAL_ZIP_JS_CHANNELS: CHANNEL[] = [CHANNEL.Facebook, CHANNEL.Google, CHANNEL.Mintegral];

async function buildChannelHtml(baseHtml: string, channel: CHANNEL, product: IProductInfo, zipJsContent: string): Promise<string> {
    let html = baseHtml;
    const apiText = getChannelApiText(channel, product);
    if (apiText) {
        html = html.replace('</head>', () => `${apiText}</head>`);
    }
    if (!NO_BASE_HREF_CHANNELS.includes(channel)) {
        html = html.replace('<head>', () => '<head>\n<base href="https://localhost/">');
    }
    html = replaceRequired(html, POLYFILLS_TAG, () => EXTERNAL_ZIP_JS_CHANNELS.includes(channel)
        ? '<script src="zip.js" type="text/javascript"></script>'
        : `<script>${zipJsContent}</script>`, 'Bật Build → Polyfills → Async Functions rồi build lại.');
    const specific = getChannelSpecificScript(channel);
    if (specific.scriptContent) {
        html = html.replace(specific.replaceTarget, () => `${specific.scriptContent}\n${specific.replaceTarget}`);
    }
    return minify(html, { collapseWhitespace: true, removeComments: true, minifyJS: false, minifyCSS: true });
}

export type OnStageProgress = (stage: 'processFiles' | 'generateZip' | 'buildHtml', current: number, total: number) => void;

/**
 * Đóng gói playable ad cho toàn bộ kênh đã chọn, ngay trong build pipeline của Cocos Creator -
 * không cần mở PlayableBuilder rời nữa.
 * @param webMobileDir  Thư mục output "web-mobile" Cocos vừa build xong (result.dest)
 * @param cocosVersion  Phiên bản engine Cocos đang dùng (result.settings.CocosEngine)
 */
export async function buildPlayableAds(webMobileDir: string, cocosVersion: string, options: IPlayableBuildOptions, onProgress?: OnStageProgress): Promise<string[]> {
    if (options.channels.length === 0 && !options.video) {
        console.warn('[playable-ads-builder] Chưa chọn kênh nào, bỏ qua đóng gói playable ad.');
        return [];
    }
    resetProcessedFiles();
    await fs.ensureDir(options.outputPath);

    const tempDir = path.join(os.tmpdir(), 'playable-ads-builder-workplace', String(Date.now()));
    await fs.ensureDir(tempDir);

    try {
        const source = await readSourceFiles(webMobileDir);
        const extVersion = getExtensionVersion();
        const baseHtml = patchBaseHtml(source, cocosVersion, extVersion);

        const collected = await collectWebMobileFiles(webMobileDir, options.compression, options.audio, tempDir);
        onProgress?.('processFiles', 1, 1);

        // Video dùng lại zip.js của Unity -> cần sinh Unity dù chưa tick chip Unity
        const zipChannels = options.video && !options.channels.includes(CHANNEL.Unity)
            ? [...options.channels, CHANNEL.Unity]
            : options.channels;
        await generateChannelZipJs(collected, zipChannels, options.product, tempDir, (current, total) => onProgress?.('generateZip', current, total));

        await ensureDirectoryExists(options.outputPath);
        let done = 0;
        for (const channel of options.channels) {
            const zipJsContent = await fs.readFile(path.join(tempDir, `${channel}.zip.js`), 'utf-8');
            const html = await buildChannelHtml(baseHtml, channel, options.product, zipJsContent);
            const fileName = generateFileName(`{channel}_${options.product.name}`, channel);
            await processChannelFiles(channel, fileName, options.outputPath, html, zipJsContent, options.product);
            done++;
            onProgress?.('buildHtml', done, options.channels.length);
        }

        if (options.video) {
            const zipJsContent = await fs.readFile(path.join(tempDir, `${CHANNEL.Unity}.zip.js`), 'utf-8');
            const html = await buildChannelHtml(baseHtml.replace('</head>', () => `${VIDEO_SCRIPT}</head>`), CHANNEL.Unity, options.product, zipJsContent);
            const fileName = `${VIDEO}_${options.product.name}.html`;
            await processChannelFiles(CHANNEL.Unity, fileName, options.outputPath, html, zipJsContent, options.product);
        }

        return getProcessedFiles();
    } finally {
        await fs.remove(tempDir).catch(() => undefined);
    }
}
