import { _decorator, Component } from "cc";
import { PREVIEW } from 'cc/env';
import { AppLovinAnalytics } from "./AppLovinAnalytics";
const { ccclass, property } = _decorator;

export var gc: GameController;

@ccclass("GameController")
export class GameController extends Component {

  onLoad() {
    gc = this;
  }

  start() {
  }

  update(deltaTime: number) { }

  // PlayableSDK chỉ có trong bản build của playable-ads-builder (không có ở preview / web-mobile thô).
  private hasSdk(): boolean {
    return typeof PlayableSDK !== 'undefined';
  }

  private ended = false;

  // Báo network game đã kết thúc (Mintegral, Vungle, Liftoff, BIGO, Kwai, Luna cần). Chỉ gửi 1 lần.
  gameEnd() {
    if (this.ended) return;
    this.ended = true;
    if (!this.hasSdk()) return;
    try {
      PlayableSDK.game_end();
    } catch (error) {
      console.warn('PlayableSDK.game_end() lỗi:', error);
    }
  }

  redirectToStore() {
    if (PREVIEW && typeof window !== 'undefined') {
      alert("CTA Button Clicked");
    }
    if (this.hasSdk()) {
      try {
        PlayableSDK.download();
      } catch (error) {
        console.warn('PlayableSDK.download() lỗi:', error);
      }
    } else {
      console.warn('Không có PlayableSDK (preview / web-mobile thô): CTA không mở store');
    }
    this.gameEnd();
    // Gửi analytics sau cùng để lỗi analytics không chặn việc mở store.
    AppLovinAnalytics.ctaClicked();
  }
}
