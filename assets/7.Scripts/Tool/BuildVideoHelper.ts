import { _decorator, Component, EventKeyboard, input, Input, KeyCode, Node, sys } from 'cc';
import SoundManager from '../Manager/SoundManager';
import { ui } from '../Manager/UI';
const { ccclass, property } = _decorator;

@ccclass('BuildVideoHelper')
export class BuildVideoHelper extends Component {
  static ins: BuildVideoHelper = null!;

  private isBuildVideo: boolean = false;
  private isSpaceUiHidden = false;
  private playFullGame = true;
  public get IsBuildVideo(): boolean { return this.isBuildVideo; }
  public get IsFullGame(): boolean { return this.isBuildVideo && this.playFullGame; }

  @property([Node]) nodeDeactiveOnBuild: Node[] = [];
  @property({ type: [Node], tooltip: 'Key 3 hides / shows these nodes (empty = the whole UI node)' }) nodeToggleBySpace: Node[] = [];

  private readonly onKeyDown = (event: EventKeyboard) => {
    switch (event.keyCode) {
      case KeyCode.DIGIT_1:
        SoundManager.ins?.toggleBgm();
        break;
      case KeyCode.DIGIT_2:
        SoundManager.ins?.toggleSfx();
        break;
      case KeyCode.DIGIT_3:
        this.toggleUi();
        break;
      case KeyCode.DIGIT_4:
        this.playFullGame = !this.playFullGame;
        break;
    }
  };

  protected onLoad(): void {
    BuildVideoHelper.ins = this;
    // The APK / native target is only built to record gameplay video, so it is always a video build
    if (sys.isNative) this.isBuildVideo = true;
    try {
      const runtimeWindow = window as Window & { checkVideo?: unknown };
      if (typeof runtimeWindow.checkVideo === 'function') {
        this.isBuildVideo = true;
      }
    } catch (error) { }

    this.updateStatus();
    if (this.isBuildVideo) input.on(Input.EventType.KEY_DOWN, this.onKeyDown, this);
  }

  protected start(): void {
    if (!this.isBuildVideo) return;
    // Video build: the music starts muted (key 1 turns it back on). Once every start() ran (SoundManager's pools ready)
    this.scheduleOnce(() => {
      const s = SoundManager.ins;
      if (!s) return;
      s.bgmOff = true;
      s.unMuteAll();
    });
  }

  updateStatus() {
    if (!this.isBuildVideo) return;
    for (let i = 0; i < this.nodeDeactiveOnBuild.length; i++) {
      const node = this.nodeDeactiveOnBuild[i];
      if (!node) continue;
      node.active = !this.isBuildVideo;
    }
  }

  protected onDestroy(): void {
    input.off(Input.EventType.KEY_DOWN, this.onKeyDown, this);
  }

  private toggleUi(): void {
    if (!this.isBuildVideo) return;
    this.isSpaceUiHidden = !this.isSpaceUiHidden;
    if (!this.nodeToggleBySpace.length && ui) {
      ui.node.active = !this.isSpaceUiHidden;
      return;
    }
    for (let i = 0; i < this.nodeToggleBySpace.length; i++) {
      const node = this.nodeToggleBySpace[i];
      if (!node) continue;
      node.active = !this.isSpaceUiHidden;
    }
  }

}
