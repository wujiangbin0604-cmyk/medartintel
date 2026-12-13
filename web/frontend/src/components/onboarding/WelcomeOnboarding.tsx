import React, { useEffect, useRef, useState } from 'react';
import { history } from '@umijs/max';
import { Alert, Button, Checkbox, Modal } from 'antd';
import { PlayCircleFilled } from '@ant-design/icons';
import GamepadIcon from '@/components/GamepadIcon';
import { request } from '@/services/api';
import { useMotionSettings } from '@/utils/motion';
import ECGPreview from './ECGPreview';
import { completeWelcome, GAME_PATH, hasCompletedWelcome, WELCOME_EVENT } from './state';
import './welcome.less';

export default function WelcomeOnboarding() {
  const { reduced } = useMotionSettings();
  const [open, setOpen] = useState(() => !hasCompletedWelcome()), [remember, setRemember] = useState(false);
  const [busy, setBusy] = useState(false), [error, setError] = useState('');
  const controller = useRef<AbortController>(); const inFlight = useRef(false);
  useEffect(() => { const show = () => { setError(''); setOpen(true); }; window.addEventListener(WELCOME_EVENT, show); return () => { window.removeEventListener(WELCOME_EVENT, show); controller.current?.abort(); }; }, []);
  const dismiss = (choice: 'browse' | 'close') => {
    controller.current?.abort(); inFlight.current = false; setBusy(false);
    completeWelcome(choice, remember); setOpen(false); setError('');
  };
  const enterGame = async () => {
    if (inFlight.current) return;
    inFlight.current = true; setBusy(true); setError('');
    controller.current?.abort(); const pending = new AbortController(); controller.current = pending;
    try {
      // Skip never calls this endpoint. Readiness checks never create a timed session.
      const config = await request<{ level_count: number }>('/api/games/heartbeat-hunter/config', { signal: pending.signal });
      if (!Number.isInteger(config.level_count) || config.level_count < 1) throw new Error('当前没有可用的游戏关卡');
      if (pending.signal.aborted) return;
      completeWelcome('challenge', remember); setOpen(false);
      history.push(`${GAME_PATH}?welcome=1`);
    } catch (e) {
      if (!pending.signal.aborted) setError(`${(e as Error).message}。请重试，或先逛逛平台。`);
    } finally { if (!pending.signal.aborted) { setBusy(false); inFlight.current = false; } }
  };
  return (
    <Modal
      open={open}
      title="欢迎来到 ECG-AI！"
      footer={null}
      width={496}
      centered
      onCancel={() => dismiss('close')}
      rootClassName={`welcome-onboarding-modal ${reduced ? 'welcome-reduced' : ''}`}
      maskClosable={false}
      transitionName=""
      maskTransitionName=""
      styles={{ mask: { background: 'rgba(12, 34, 71, .35)', backdropFilter: 'blur(4px)' } }}
    >
      <div className="welcome-onboarding" data-testid="welcome-onboarding" data-reduced={reduced}>
        <div className="welcome-visual">
          <div className="welcome-brand"><GamepadIcon />心电小游戏</div>
          <ECGPreview />
          <span className="welcome-preview-caption">心电波形预览</span>
        </div>
        <div className="welcome-copy">
          <h2>先来一局「心跳猎人」？</h2>
          <p>在真实心电图上点出你认为异常的心拍，交卷后和专家标注对照，看看你找对了几个。</p>
          {error && <Alert type="warning" showIcon title="游戏暂时不可用" description={error} />}
          <div className="welcome-buttons">
            <Button type="primary" aria-label="开始心跳挑战" loading={busy} onClick={enterGame}
              icon={<PlayCircleFilled aria-hidden="true" />}>
              开始心跳挑战
            </Button>
            <Button onClick={() => dismiss('browse')}>先逛逛平台</Button>
          </div>
          <div className="welcome-footer">
            <Checkbox checked={remember} onChange={e => setRemember(e.target.checked)}>
              下次不再自动显示
            </Checkbox>
          </div>
        </div>
      </div>
    </Modal>
  );
}
