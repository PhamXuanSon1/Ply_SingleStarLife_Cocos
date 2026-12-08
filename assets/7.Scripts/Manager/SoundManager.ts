import { AudioSource, CCObject, Component, Game, _decorator, game, instantiate} from 'cc';
const {ccclass, property} = _decorator;

export enum SoundType{
    BGM,
    Spawn,
    Full,
    Touch,
    Match,
    Pixel,
    Lose,
    Win,
    Block,
    Click,
}

export var sm: SoundManager = null;

// Số bản clone tạo sẵn cho mỗi AudioSource để playSoundDup phát chồng.
const DUP_POOL_SIZE = 10;

@ccclass
export default class SoundManager extends Component {

    static get ins(): SoundManager {
        return sm;
    }

    onLoad() {
        sm = this;
    }

    audiosource: AudioSource[] = [];
    volumes: number[] = [];
    fail: boolean = false;
    playBG: boolean = false;
    // Tắt riêng nhạc nền / hiệu ứng (BuildVideoHelper dùng khi quay video).
    bgmOff: boolean = false;
    sfxOff: boolean = false;

    pools: AudioSource[][] = [];
    currents: AudioSource[][] = [];

    private muted: boolean = false;
    // Mã của lần phát hiện tại trên mỗi clone: timer của lần phát cũ không được dừng lần phát mới.
    private playIds: Map<AudioSource, number> = new Map();

    playSound(type: SoundType, loop: boolean = false, call = () => {}): AudioSource | null {
        if(this.fail) return null;
        let audio = this.audiosource[type];
        if(!audio) return null;
        audio.loop = loop;
        audio.play();
        // scheduleOnce theo đồng hồ của engine: dừng khi game pause và huỷ khi node bị destroy (setTimeout thì không).
        this.scheduleOnce(() => call(), audio.duration);
        return audio;
    }

    playSoundDup(type: SoundType, loop: boolean = false, call = () => {}): AudioSource | null {
        if(this.fail) return null;
        if(!this.audiosource[type]) return null;
        let audio = this.pools[type].pop() ?? this.createClone(this.audiosource[type]);
        let id = (this.playIds.get(audio) ?? 0) + 1;
        this.playIds.set(audio, id);
        audio.loop = loop;
        audio.volume = this.volumeOf(type);
        audio.play();
        this.currents[type].push(audio);
        this.scheduleOnce(() => {
            call();
            // Clone đã bị despawn hoặc dùng cho lần phát khác thì bỏ qua.
            if(this.playIds.get(audio) !== id) return;
            // Bản không lặp tự trả về pool khi phát xong; bản lặp phải gọi despawn.
            if(!audio.loop) this.despawn(audio, type);
        }, audio.duration);
        return audio;
    }

    despawn(audio: AudioSource, type?: SoundType) {
        if(type === undefined) {
            let origin = this.audiosource.find(a => a.name == audio.name);
            type = this.audiosource.indexOf(origin);
        }
        let index = this.currents[type]?.indexOf(audio) ?? -1;
        if(index < 0) return;
        this.playIds.set(audio, (this.playIds.get(audio) ?? 0) + 1);
        this.currents[type].splice(index, 1);
        audio.stop();
        this.pools[type].push(audio);
    }

    validPlayDub(audio: AudioSource) {
        if(this.fail) return;
        if(!audio) return;
        if(audio.playing) return;
        audio.play();
    }

    isPlaying(type: SoundType): boolean {
        return this.audiosource[type]?.playing;
    }


    playSounds(types: SoundType[], loop: boolean = false, step: number = 0, call = () => {}){
        this.playNext(types, 0, loop, step, call);
    }

    playNext(types: SoundType[], index: number, loop: boolean = false, step: number = 0, call = () => {}){
        if(index >= types.length) return;
        let beLoop = false;
        if(index == types.length-1) {
            beLoop = loop;
            call();
        }
        let audio = this.playSound(types[index], beLoop);
        if(!audio) return;
        this.scheduleOnce(() => {
            this.playNext(types, index+1, loop, step, call);
        }, (audio.duration + step)*0.5);
    }

    // Dừng hẳn mọi âm thanh và không phát lại nữa cho tới hết phiên.
    stopAll(){
        this.fail = true;
        for(let i = 0; i < this.audiosource.length; i++){
            this.audiosource[i]?.stop();
            this.pools[i]?.forEach(a => a.stop());
            this.currents[i]?.forEach(a => a.stop());
        }
    }

    stopSound(type: SoundType){
        this.audiosource[type]?.stop();
    }


    // Shell cũ báo âm lượng qua window.volume (builder hiện tại không dùng).
    checkAudio() {
        //@ts-ignore
        if(window.volume !== undefined) {
            //@ts-ignore
            if(window.volume >= 10) {
                this.unMuteAll();
            } else {
                this.muteAll();
            }
        }
    }

    playBgMusic() {
        if(this.playBG) return;
        this.playBG = true;

        this.scheduleOnce(() => {
            this.playSound(SoundType.BGM, false, () => {
                this.playSound(SoundType.BGM, true);
            });
        }, 0.1);
    }

    start () {
        this.audiosource = this.node.getComponentsInChildren(AudioSource);
        this.volumes = this.audiosource.map(a => a.volume);
        this.pools = this.audiosource.map(() => []);
        this.currents = this.audiosource.map(() => []);
        this.audiosource.forEach((a, i) => {
            for(let index = 0; index < DUP_POOL_SIZE; index ++) {
                this.pools[i].push(this.createClone(a));
            }
        });
        this.eventSound();
        this.schedule(this.checkAudio, 1);
        this.checkAudio();
        this.applyVolume();
    }

    private createClone(source: AudioSource): AudioSource {
        let clone = instantiate(source.node).getComponent(AudioSource)!;
        clone.playOnAwake = false;
        clone.node._objFlags = CCObject.Flags.DontSave | CCObject.Flags.HideInHierarchy;
        clone.node.parent = this.node;
        return clone;
    }

    eventSound() {
        game.on(Game.EVENT_HIDE, () => {
            this.muteAll();
        });

        game.on(Game.EVENT_SHOW, () => {
            this.unMuteAll();
        });

        window.addEventListener("audioChanged", (e: CustomEvent) => {
            if (e.detail.mute) {
                this.muteAll();
            } else {
                this.unMuteAll();
            }
        });

        document.addEventListener("visibilitychange", () => {
            if(document.hidden) {
                this.muteAll();
            } else {
                this.unMuteAll();
            }
        });

        // Thiết bị khoá / mở màn hình
        document.addEventListener("pause", () => this.muteAll());
        document.addEventListener("play", () => this.unMuteAll());
    }

    public muteAll(): void {
        this.muted = true;
        this.applyVolume();
    }

    // Khôi phục âm lượng gốc (vẫn giữ bgmOff / sfxOff).
    public unMuteAll(): void {
        this.muted = false;
        this.applyVolume();
    }

    toggleBgm() {
        this.bgmOff = !this.bgmOff;
        this.applyVolume();
    }

    toggleSfx() {
        this.sfxOff = !this.sfxOff;
        this.applyVolume();
    }

    private volumeOf(index: number): number {
        if(this.muted) return 0;
        if(index == SoundType.BGM ? this.bgmOff : this.sfxOff) return 0;
        return this.volumes[index] ?? 1;
    }

    applyVolume() {
        for(let i = 0; i < this.audiosource.length; i++){
            let volume = this.volumeOf(i);
            if(this.audiosource[i]) this.audiosource[i].volume = volume;
            this.pools[i]?.forEach(a => a.volume = volume);
            this.currents[i]?.forEach(a => a.volume = volume);
        }
    }
}
