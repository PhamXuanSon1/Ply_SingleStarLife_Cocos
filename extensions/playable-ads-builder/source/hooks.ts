import * as path from 'path';
import * as fs from 'fs-extra';
import { BuildHook, IBuildResult, ITaskOptions } from '../@types';
import { PACKAGE_NAME } from './global';
import { CHANNEL_SORTED, channelFieldKey, checkStoreLinks, CompressionType, VIDEO } from './channels';
import { buildPlayableAds } from './playable-build';
import { sanitizeFolderName } from './packager';

function log(...arg: any[]) {
    return console.log(`[${PACKAGE_NAME}]`, ...arg);
}

/** Mỗi kênh giờ là 1 field checkbox độc lập (packages.playable-ads-builder.channel_<Tên>) */
function resolveSelectedChannels(pkgOptions: any) {
    return CHANNEL_SORTED.filter(channel => pkgOptions[channelFieldKey(channel)] === true);
}

export const throwError: BuildHook.throwError = true;

export const load: BuildHook.load = async function() {
    log('load');
};

export const unload: BuildHook.unload = async function() {
    log('unload');
};

/** Thư mục Cocos sẽ ghi bản web-mobile: <buildPath>/<outputName>, buildPath dạng "project://build" hoặc đường dẫn tuyệt đối. */
function resolveBuildDest(options: ITaskOptions): string | null {
    const buildPath = (options.buildPath || '').trim();
    const outputName = (options.outputName || '').trim();
    if (!buildPath || !outputName) {
        return null;
    }
    const projectRoot = (typeof Editor !== 'undefined' && Editor.Project && Editor.Project.path) || '';
    const base = buildPath.startsWith('project://')
        ? (projectRoot ? path.join(projectRoot, buildPath.slice('project://'.length)) : '')
        : buildPath;
    return base ? path.join(base, outputName) : null;
}

/**
 * Cocos không dọn thư mục web-mobile giữa các lần build: asset của lần trước còn nằm lại (ví dụ ảnh gốc đã gộp
 * vào auto-atlas) và bị đóng gói thêm một lần. Xoá thư mục đích trước khi build để bản ra chỉ có đúng file của
 * lần build này. Chỉ làm khi task có bật playable-ads-builder.
 */
export const onBeforeBuild: BuildHook.onBeforeBuild = async function(options: ITaskOptions) {
    if (!options.packages || !options.packages[PACKAGE_NAME]) {
        return;
    }
    const dest = resolveBuildDest(options);
    if (!dest) {
        console.warn(`[${PACKAGE_NAME}] Không xác định được thư mục build (buildPath "${options.buildPath}", outputName "${options.outputName}"), không dọn file cũ.`);
        return;
    }
    if (await fs.pathExists(dest)) {
        await fs.remove(dest);
        log(`Đã xoá ${dest} trước khi build để không gói lại file của lần build trước.`);
    }
};

export const onError: BuildHook.onError = async function() {
    console.warn(`[${PACKAGE_NAME}] Build gặp lỗi, bỏ qua bước đóng gói playable ad.`);
};

/**
 * Sau khi Cocos build xong web-mobile, đóng gói playable ad cho tất cả kênh đã chọn -
 * không cần mở PlayableBuilder rời nữa.
 */
export const onAfterBuild: BuildHook.onAfterBuild = async function(options: ITaskOptions, result: IBuildResult) {
    const pkgOptions = options.packages[PACKAGE_NAME];
    if (!pkgOptions) {
        return;
    }
    // Dùng luôn trường "Name" gốc ở đầu panel Build (options.name) làm tên game,
    // không cần field riêng của plugin nữa.
    const gameName = (options.name || '').trim();
    if (!gameName) {
        console.warn(`[${PACKAGE_NAME}] Chưa đặt Name cho build task, bỏ qua đóng gói playable ad.`);
        return;
    }
    const channels = resolveSelectedChannels(pkgOptions);
    const video = pkgOptions[channelFieldKey(VIDEO)] === true;
    if (channels.length === 0 && !video) {
        log('Chưa tick kênh quảng cáo nào trong panel Build, bỏ qua đóng gói playable ad.');
        return;
    }

    if ((options as any).md5Cache) {
        const msg = 'MD5 Cache đang bật: builder vá index.html bằng chuỗi cố định nên sẽ không khớp. Tắt MD5 Cache trong Build panel rồi build lại.';
        console.error(`[${PACKAGE_NAME}] ${msg}`);
        throw new Error(msg);
    }

    // Thiếu store link chỉ báo đỏ trong Console, vẫn đóng gói (file ra vẫn chạy, chỉ CTA không mở store).
    const storeCheck = checkStoreLinks(channels, video, pkgOptions.appleUrl || '', pkgOptions.googleUrl || '');
    storeCheck.warnings.forEach(warning => console.warn(`[${PACKAGE_NAME}] ${warning}`));
    if (storeCheck.error) {
        console.error(`[${PACKAGE_NAME}] ${storeCheck.error}`);
    }

    const webMobileDir = result.dest;
    // Mặc định: ./build/playable/<game_name>, nằm trong ./build (đã gitignore) nên không commit nhầm file xuất
    // (build = cha của web-mobile -> webMobileDir/.. = ./build).
    // Output Path tương đối tính theo thư mục project (giống Size Inspector), không theo cwd của Editor.
    const projectRoot = (typeof Editor !== 'undefined' && Editor.Project && Editor.Project.path) || process.cwd();
    const outputPath = pkgOptions.outputPath && pkgOptions.outputPath.trim()
        ? path.resolve(projectRoot, pkgOptions.outputPath.trim())
        : path.join(webMobileDir, '..', 'playable', sanitizeFolderName(gameName));
    const cocosVersion = (result.settings && (result.settings as any).CocosEngine) || 'unknown';

    log(`Bắt đầu đóng gói playable ad cho ${channels.length} kênh -> ${outputPath}`);

    try {
        const processed = await buildPlayableAds(webMobileDir, cocosVersion, {
            product: {
                name: gameName,
                appleUrl: pkgOptions.appleUrl || '',
                googleUrl: pkgOptions.googleUrl || '',
            },
            channels,
            video,
            outputPath,
            compression: {
                type: (pkgOptions.compressionType || CompressionType.Lossy) as CompressionType,
                quality: typeof pkgOptions.compressionQuality === 'number' ? pkgOptions.compressionQuality : 80,
            },
            audio: {
                enabled: pkgOptions.audioCompressionEnabled !== false,
                bitrate: typeof pkgOptions.audioBitrate === 'number' ? pkgOptions.audioBitrate : 64,
            },
        }, (stage, current, total) => {
            log(`[${stage}] ${current}/${total}`);
        });

        log(`Đóng gói playable ad hoàn tất (${processed.length} file):`);
        processed.forEach(f => log(`  - ${f}`));
    } catch (err) {
        console.error(`[${PACKAGE_NAME}] Đóng gói playable ad thất bại:`, err);
        throw err;
    }
};
