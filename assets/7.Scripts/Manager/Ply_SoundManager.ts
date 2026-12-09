import { _decorator, AudioClip, AudioSource, CCFloat, CCInteger, Enum, game, Game, Node } from 'cc';
import { Ply_Singleton } from './Ply_Singleton';
const { ccclass, property } = _decorator;

/**
 * Hiệu ứng âm thanh (FX) của StarLife, lấy theo AudioKey / clip của game gốc
 * (Services.Audio.AudioConfigSO + AudioSource "sourceFX" của GameplayScene).
 * Nhạc: hai lớp beat + vocal như game gốc (playMusic / setVocalActive); `bgm1` là nhạc một lớp dự phòng.
 */
export enum FxType {
    ButtonClick = 0,
    PopupOpen = 1,
    PopupClose = 2,
    CoinAppear = 3,
    CoinIn = 4,
    PayCard = 5,
    CashLoop = 6,
    Win = 7,
    Lose = 8,
}
Enum(FxType);

const FX_TYPE_COUNT = 9;

/** Một clip FX: file, âm lượng, số lần phát chồng. */
@ccclass('SoundData')
class SoundData {
    @property({ type: AudioClip, displayName: 'File âm thanh', tooltip: 'AudioClip của hiệu ứng; để trống thì không phát.' })
    clip: AudioClip | null = null;

    @property({ type: CCFloat, range: [0, 1], slide: true, displayName: 'Âm lượng', tooltip: 'Âm lượng phát (0..1).' })
    volume: number = 1;

    @property({ type: CCInteger, displayName: 'Số lần phát chồng', tooltip: 'Phát chồng cùng lúc trong playFx để to hơn (1 = một lần).' })
    repeatCount: number = 1;
}

/** Bảng FX, mỗi trường ứng với một FxType (xem FX_FIELDS). */
@ccclass('FxAudio')
class FxAudio {
    @property({ type: SoundData, displayName: 'Bấm nút', tooltip: 'ButtonClick: SE_BUTTON_2.' })
    buttonClick: SoundData = new SoundData();

    @property({ type: SoundData, displayName: 'Mở popup', tooltip: 'PopupOpen: sfx_popup_on.' })
    popupOpen: SoundData = new SoundData();

    @property({ type: SoundData, displayName: 'Đóng popup', tooltip: 'PopupClose: sfx_popup_off.' })
    popupClose: SoundData = new SoundData();

    @property({ type: SoundData, displayName: 'Tiền hiện ra', tooltip: 'CoinAppear: coin_apear (thưởng bay ra).' })
    coinAppear: SoundData = new SoundData();

    @property({ type: SoundData, displayName: 'Tiền vào ví', tooltip: 'CoinIn: coin_in (thưởng bay vào HUD).' })
    coinIn: SoundData = new SoundData();

    @property({ type: SoundData, displayName: 'Tiêu tiền', tooltip: 'PayCard: pay_card (nâng cấp / mua).' })
    payCard: SoundData = new SoundData();

    @property({ type: SoundData, displayName: 'Tiền chảy (loop)', tooltip: 'CashLoop: SE_CASH, lặp trong lúc giữ chạm.' })
    cashLoop: SoundData = new SoundData();

    @property({ type: SoundData, displayName: 'Thắng', tooltip: 'Win: endcard thắng (để trống nếu không dùng).' })
    win: SoundData = new SoundData();

    @property({ type: SoundData, displayName: 'Thua', tooltip: 'Lose: endcard thua (để trống nếu không dùng).' })
    lose: SoundData = new SoundData();
}

const FX_FIELDS: Record<FxType, keyof FxAudio> = {
    [FxType.ButtonClick]: 'buttonClick',
    [FxType.PopupOpen]: 'popupOpen',
    [FxType.PopupClose]: 'popupClose',
    [FxType.CoinAppear]: 'coinAppear',
    [FxType.CoinIn]: 'coinIn',
    [FxType.PayCard]: 'payCard',
    [FxType.CashLoop]: 'cashLoop',
    [FxType.Win]: 'win',
    [FxType.Lose]: 'lose',
};

/**
 * Quản lý âm thanh (bản Ply_SoundManager của team, thay SoundManager của base).
 * Truy cập: Ply_SoundManager.Ins.
 *
 * - FX: mỗi FxType một AudioSource con tự tạo (playFx / playFxOneShot / playLoopFx / stopFx).
 * - Nhạc 2 lớp: playMusic() phát beat + vocal (vocal câm); setVocalActive(true/false) khi giữ / thả chạm.
 * - BGM một lớp dự phòng: AudioSource `bgm1` (playBGM / stopBGM).
 * - Trang bị ẩn (EVENT_HIDE, visibilitychange, pause) thì âm lượng về 0, hiện lại thì trả về.
 * - stopAll(): tắt hẳn tới hết phiên (gọi khi bấm CTA).
 * - toggleBgm / toggleSfx: BuildVideoHelper dùng khi quay video.
 */
@ccclass('Ply_SoundManager')
export class Ply_SoundManager extends Ply_Singleton {

    public static Ins: Ply_SoundManager | null = null;

    @property({ type: FxAudio, displayName: 'Âm thanh hiệu ứng', tooltip: 'Bảng âm thanh FX, mỗi trường ứng với một FxType.' })
    fxAudio: FxAudio = new FxAudio();

    @property({ type: AudioSource, displayName: 'Nhạc nền', tooltip: 'AudioSource phát nhạc nền (BGM).' })
    bgm1: AudioSource | null = null;

    @property({ type: AudioSource, group: 'Nhạc 2 lớp', displayName: 'Beat', tooltip: 'AudioSource phần beat (BGM_x_BEAT), lặp liên tục từ chạm đầu. Âm lượng lấy theo volume của AudioSource.' })
    beat: AudioSource | null = null;

    @property({ type: AudioSource, group: 'Nhạc 2 lớp', displayName: 'Vocal', tooltip: 'AudioSource phần giọng hát (BGM_x_VOCAL), cùng độ dài với beat, chỉ nghe khi giữ chạm. Volume của AudioSource là mức khi bật hết.' })
    vocal: AudioSource | null = null;

    @property({ group: 'Nhạc 2 lớp', tooltip: 'Thời gian vocal hiện dần khi bắt đầu giữ (giây). Gốc 0.25.' })
    vocalFadeIn = 0.25;

    @property({ group: 'Nhạc 2 lớp', tooltip: 'Thời gian vocal tắt dần sau setVocalActive(false) (giây). Gốc 1.' })
    vocalFadeOut = 1;

    @property({ group: 'Nhạc 2 lớp', tooltip: 'Vocal lệch beat quá ngưỡng này (giây) thì kéo lại cho khớp nhịp.' })
    vocalSyncThreshold = 0.05;

    /** Tắt riêng nhạc nền / FX (BuildVideoHelper). */
    bgmOff = false;
    sfxOff = false;

    private fxSources: (AudioSource | null)[] = new Array(FX_TYPE_COUNT).fill(null);
    private readonly clipSources = new Map<AudioClip, AudioSource>();
    private isMute = false;
    private hidden = false;
    private bgmVolume = 1;
    private beatVolume = 1;
    private vocalVolume = 1;
    private vocalOn = false;
    private vocalWeight = 0;      // 0..1, nhân với volume gốc của vocal

    onLoad() {
        super.onLoad();
        Ply_SoundManager.Ins = this;
        if (this.bgm1) this.bgmVolume = this.bgm1.volume;
        if (this.beat) this.beatVolume = this.beat.volume;
        if (this.vocal) {
            this.vocalVolume = this.vocal.volume;
            this.vocal.volume = 0;
        }
        this.listenVisibility();
    }

    // ───────────── FX ─────────────

    /** Phát FX ngay; đang phát thì phát lại từ đầu. */
    public playFx(fxType: FxType): void {
        const data = this.getSoundData(fxType);
        if (this.isMute || !data?.clip) return;
        const source = this.sourceOf(fxType);
        source.loop = false;
        source.clip = data.clip;
        source.volume = this.fxVolume(data.volume);
        source.play();
        for (let i = 1; i < data.repeatCount; i++) source.playOneShot(data.clip, this.fxVolume(data.volume));
    }

    /** Phát FX chồng lên (không cắt tiếng đang phát). */
    public playFxOneShot(fxType: FxType, volumeScale: number = 1): void {
        const data = this.getSoundData(fxType);
        if (this.isMute || !data?.clip) return;
        this.sourceOf(fxType).playOneShot(data.clip, this.fxVolume(data.volume * volumeScale));
    }

    /** Phát FX lặp (ví dụ CashLoop khi giữ chạm). Đang lặp thì không phát lại. */
    public playLoopFx(fxType: FxType): void {
        const data = this.getSoundData(fxType);
        if (this.isMute || !data?.clip) return;
        const source = this.sourceOf(fxType);
        if (source.playing && source.loop && source.clip === data.clip) return;
        source.clip = data.clip;
        source.volume = this.fxVolume(data.volume);
        source.loop = true;
        source.play();
    }

    public stopFx(fxType: FxType): void {
        this.fxSources[fxType as number]?.stop();
    }

    public isPlayingFx(fxType: FxType): boolean {
        return !!this.fxSources[fxType as number]?.playing;
    }

    /** Phát một AudioClip bất kỳ, mỗi clip một kênh, phát lại từ đầu. */
    public playClip(clip: AudioClip | null, volume: number = 1): void {
        if (this.isMute || !clip) return;
        let source = this.clipSources.get(clip);
        if (!source) {
            source = this.createAudioSource(`SoundClip_${clip.name}`);
            source.clip = clip;
            this.clipSources.set(clip, source);
        }
        source.loop = false;
        source.volume = this.fxVolume(volume);
        source.stop();
        source.play();
    }

    /** Alias cho playFx (UI của base gọi playSound). */
    public playSound(fxType: FxType): void {
        this.playFx(fxType);
    }

    // ───────────── BGM ─────────────

    public playBGM(): void {
        if (this.isMute || !this.bgm1 || this.bgm1.playing) return;
        this.bgm1.loop = true;
        this.bgm1.volume = this.bgmVol();
        this.bgm1.play();
    }

    public stopBGM(): void {
        this.bgm1?.stop();
    }

    // ───────────── nhạc 2 lớp (beat + vocal) ─────────────

    /** Bắt đầu nhạc 2 lớp: beat nghe ngay, vocal chạy song song ở âm lượng 0. Thiếu clip thì dùng bgm1. */
    public playMusic(): void {
        if (this.isMute) return;
        if (!this.beat?.clip) { this.playBGM(); return; }
        if (this.beat.playing) return;
        this.beat.loop = true;
        this.beat.volume = this.musicVol(this.beatVolume);
        this.beat.play();
        if (this.vocal?.clip) {
            this.vocal.loop = true;
            this.vocal.volume = this.musicVol(this.vocalVolume * this.vocalWeight);
            this.vocal.play();
        }
    }

    /** Bật: vocal hiện dần (vocalFadeIn). Tắt: vocal tắt dần ngay (vocalFadeOut). Khi nào tắt do người gọi quyết định (HoldSound: lúc nhân vật về idle). */
    public setVocalActive(on: boolean): void {
        this.vocalOn = on;
    }

    update(dt: number): void {
        if (!this.vocal || this.isMute) return;
        if (this.vocalOn) {
            this.vocalWeight = Math.min(1, this.vocalWeight + dt / Math.max(0.001, this.vocalFadeIn));
        } else {
            this.vocalWeight = Math.max(0, this.vocalWeight - dt / Math.max(0.001, this.vocalFadeOut));
        }
        this.vocal.volume = this.musicVol(this.vocalVolume * this.vocalWeight);
        // Giữ vocal khớp nhịp beat (game gốc: SyncVocalStemToBeats)
        const b = this.beat;
        if (b?.playing && this.vocal.playing && Math.abs(this.vocal.currentTime - b.currentTime) > this.vocalSyncThreshold) {
            this.vocal.currentTime = b.currentTime;
        }
    }

    // ───────────── tắt / bật ─────────────

    /** Tắt hẳn mọi âm thanh tới hết phiên (CTA). */
    public stopAll(): void {
        this.isMute = true;
        this.bgm1?.stop();
        this.beat?.stop();
        this.vocal?.stop();
        this.fxSources.forEach(s => s?.stop());
        this.clipSources.forEach(s => s.stop());
    }

    public toggleBgm(): void {
        this.bgmOff = !this.bgmOff;
        this.applyVolume();
    }

    public toggleSfx(): void {
        this.sfxOff = !this.sfxOff;
        this.applyVolume();
    }

    /** Âm lượng về 0 (trang ẩn), vẫn giữ trạng thái phát. */
    public muteAll(): void {
        this.hidden = true;
        this.applyVolume();
    }

    public unMuteAll(): void {
        this.hidden = false;
        this.applyVolume();
    }

    // ───────────── nội bộ ─────────────

    private listenVisibility(): void {
        game.on(Game.EVENT_HIDE, this.muteAll, this);
        game.on(Game.EVENT_SHOW, this.unMuteAll, this);
        document.addEventListener('visibilitychange', this.onVisibility);
        document.addEventListener('pause', this.onPause);
        document.addEventListener('play', this.onPlay);
    }

    private onVisibility = (): void => { document.hidden ? this.muteAll() : this.unMuteAll(); };
    private onPause = (): void => this.muteAll();
    private onPlay = (): void => this.unMuteAll();

    private fxVolume(v: number): number {
        return this.hidden || this.sfxOff ? 0 : v;
    }

    private bgmVol(): number {
        return this.hidden || this.bgmOff ? 0 : this.bgmVolume;
    }

    private musicVol(v: number): number {
        return this.hidden || this.bgmOff ? 0 : v;
    }

    private applyVolume(): void {
        if (this.bgm1) this.bgm1.volume = this.bgmVol();
        if (this.beat) this.beat.volume = this.musicVol(this.beatVolume);
        if (this.vocal) this.vocal.volume = this.musicVol(this.vocalVolume * this.vocalWeight);
        for (let i = 0; i < FX_TYPE_COUNT; i++) {
            const s = this.fxSources[i];
            if (s) s.volume = this.fxVolume(this.getSoundData(i as FxType)?.volume ?? 1);
        }
        this.clipSources.forEach(s => s.volume = this.fxVolume(1));
    }

    private getSoundData(type: FxType): SoundData | null {
        const field = FX_FIELDS[type];
        return field ? this.fxAudio[field] : null;
    }

    private sourceOf(fxType: FxType): AudioSource {
        const i = fxType as number;
        if (!this.fxSources[i]) this.fxSources[i] = this.createAudioSource(`SoundFX_${FxType[fxType]}`);
        return this.fxSources[i]!;
    }

    private createAudioSource(name: string): AudioSource {
        const audioNode = new Node(name);
        audioNode.setParent(this.node);
        const s = audioNode.addComponent(AudioSource);
        s.playOnAwake = false;
        return s;
    }

    onDestroy() {
        game.off(Game.EVENT_HIDE, this.muteAll, this);
        game.off(Game.EVENT_SHOW, this.unMuteAll, this);
        document.removeEventListener('visibilitychange', this.onVisibility);
        document.removeEventListener('pause', this.onPause);
        document.removeEventListener('play', this.onPlay);
        super.onDestroy();
        if (Ply_SoundManager.Ins === this) Ply_SoundManager.Ins = null;
    }
}
