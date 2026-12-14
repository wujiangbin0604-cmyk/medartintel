import React from 'react';
import { Button, Space, Typography } from 'antd';
import { DownloadOutlined } from '@ant-design/icons';

export default function Paper() {
  return (
    <article style={{ maxWidth: 1060, margin: '0 auto', padding: '24px 12px' }}>
      <Typography.Text type="secondary">医学人工智能课程论文 · V7 格式终稿</Typography.Text>
      <Typography.Title level={2}>心电智能分析中的节律融合与自主决策研究</Typography.Title>
      <Typography.Paragraph>基于强化学习与大语言模型的科研Agent</Typography.Paragraph>
      <Space wrap>
        <Button type="primary" href="/api/paper/pdf" target="_blank" rel="noopener">打开 PDF</Button>
        {['pdf', 'docx', 'md'].map(format => (
          <Button key={format} icon={<DownloadOutlined />} href={'/api/paper/' + format + '?download=true'}>
            下载 {format.toUpperCase()}
          </Button>
        ))}
      </Space>
      <Typography.Paragraph style={{ marginTop: 20 }}>
        不同策略接受的心拍集合不同，需结合覆盖率和成本解读分类结果。20 项独立提取得到 10 条候选经验，0 条通过激活条件。
      </Typography.Paragraph>
      <iframe title="论文预览" src="/api/paper/pdf" style={{ width: '100%', height: '72vh', border: 0 }} />
    </article>
  );
}
