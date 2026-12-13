import React from 'react';
import { Link } from '@umijs/max';
import { Dropdown } from 'antd';
import { AppstoreOutlined, SettingOutlined } from '@ant-design/icons';
import GamepadIcon from '@/components/GamepadIcon';
import { showWelcome } from '@/components/onboarding/state';
import { ECGMark } from '@/components/MedicalVisuals';
import { useMotionSettings, type MotionMode } from '@/utils/motion';

const more = [
  ['智能心电 Agent', '/agent'],
  ['强化学习实验室', '/rl-lab'],
  ['Agent Research Lab', '/agent-lab'],
  ['互动实验室', '/interactive-lab'],
  ['数据总览', '/dashboard'],
  ['完整波形工作台', '/ai-detection'],
  ['AI 智能检测', '/ai-inference'],
  ['节律融合与可靠性', '/rhythm-lab'],
  ['经验认知实验室', '/experience-lab'],
  ['错误与泛化分析', '/generalization'],
  ['科研图库', '/gallery'],
  ['课程答辩演示', '/presentation-demo'],
  ['心跳猎人', '/interactive-lab/heartbeat-hunter'],
];

export default function Header({
  page,
  query,
  replayQuery,
  online,
}: {
  page: string;
  query: string;
  replayQuery: string;
  online: boolean | undefined;
}) {
  const { mode, setMode } = useMotionSettings();
  const tabs = [
    ['/', '项目总览'],
    ['/analysis', '心拍分析'],
    ['/experiments', '模型实验'],
    ['/agent', '智能 Agent'],
    ['/replay', '分歧回放'],
  ];
  return (
    <header className="studio-header">
      <div className="studio-width">
        <Link className="studio-brand" to="/">
          <ECGMark />
          ECG-AI
        </Link>
        <nav aria-label="主导航">
          {tabs.map(([path, name]) => (
            <Link
              key={path}
              aria-current={page === path ? 'page' : undefined}
              to={path + (path === '/analysis' ? query : path === '/replay' ? replayQuery : '')}
            >
              {name}
            </Link>
          ))}
        </nav>
        <div className="studio-tools">
          <span className="studio-status" data-online={online}>
            {online === false ? '服务不可用' : 'MIT-BIH'}
          </span>
          {page === '/' && (
            <button type="button" className="studio-game" aria-label="心跳猎人" aria-haspopup="dialog"
              title="心跳猎人" onClick={showWelcome}>
              <GamepadIcon /><span>心跳猎人</span>
            </button>
          )}
          <Dropdown
            trigger={['click']}
            menu={{
              selectable: true,
              selectedKeys: [mode],
              items: [
                { key: 'full', label: '完整动效' },
                { key: 'standard', label: '标准动效' },
                { key: 'reduced', label: '减少动效' },
              ],
              onClick: ({ key }) => setMode(key as MotionMode),
            }}
          >
            <button className="studio-icon" aria-label="动画设置" title="动画设置">
              <SettingOutlined aria-hidden="true" />
            </button>
          </Dropdown>
          <Dropdown
            trigger={['click']}
            menu={{
              items: more.map(([label, path]) => ({ key: path, label: <Link to={path}>{label}</Link> })),
            }}
          >
            <button className="studio-more" aria-label="全部功能">
              <AppstoreOutlined aria-hidden="true" />
              全部功能
            </button>
          </Dropdown>
        </div>
      </div>
    </header>
  );
}
