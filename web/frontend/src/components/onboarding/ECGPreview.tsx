import React, { useId } from 'react';
import { motion } from 'motion/react';
import { useMotionSettings } from '@/utils/motion';

// Illustrated trace only. No game or patient data is requested on page load.
const trace = [
  'M-4 88 H14 q7 -10 14 0 h8 l5 6 5 -48 6 58 6 -16 h5 q12 -19 26 0 H109',
  'q7 -10 14 0 h8 l5 6 5 -48 6 58 6 -16 h5 q12 -19 26 0 H200',
  'C211 88 213 79 218 89 C225 99 227 131 234 131 S243 40 253 40 C264 40 264 109 289 91 Q304 80 318 88 H337',
  'q7 -10 14 0 h8 l5 6 5 -48 6 58 6 -16 h5 q12 -19 26 0 H432',
  'q7 -10 14 0 h8 l5 6 5 -48 6 58 6 -16 H500',
].join(' ');

export default function ECGPreview({ compact = false }: { compact?: boolean }) {
  const { reduced } = useMotionSettings();
  const id = useId().replace(/:/g, '');
  return (
    <div className="welcome-preview-chart" aria-label="心跳猎人心电波形示意图" role="img">
      <svg viewBox="0 0 496 160" aria-hidden="true">
        <defs>
          <linearGradient id={id}>
            <stop stopColor="#1596dc" />
            <stop offset=".39" stopColor="#115cf3" />
            <stop offset=".45" stopColor="#ee476a" />
            <stop offset=".55" stopColor="#ee476a" />
            <stop offset=".62" stopColor="#115cf3" />
            <stop offset="1" stopColor="#1596dc" />
          </linearGradient>
        </defs>
        <motion.path d={trace} stroke={`url(#${id})`} strokeWidth="2.8" strokeLinejoin="round" fill="none"
          initial={{ pathLength: reduced ? 1 : 0 }} animate={{ pathLength: 1 }}
          transition={{ duration: reduced ? 0 : 1, ease: 'easeInOut' }} />
        {!compact && (
          <motion.g transform="translate(253 40)" initial={{ opacity: reduced ? 1 : 0 }}
            animate={{ opacity: 1 }} transition={{ delay: reduced ? 0 : .55, duration: reduced ? 0 : .2 }}>
            <motion.circle fill="none" stroke="#ee476a" strokeWidth="1.5" initial={{ r: 9, opacity: 0 }}
              animate={{ r: 38, opacity: reduced ? 0 : [.65, 0] }}
              transition={{ duration: reduced ? 0 : .82, delay: reduced ? 0 : .66 }} />
            <circle r="16" fill="#ee476a" fillOpacity=".12" stroke="#ee476a" strokeOpacity=".36" />
            <circle r="7" fill="#ee476a" stroke="white" strokeWidth="3" />
            <path d="M7 6l7 28 5-9 7 9 5-4-8-9 10-2Z" stroke="#fff" strokeWidth="2.4"
              strokeLinejoin="round" fill="#16355e" />
          </motion.g>
        )}
      </svg>
    </div>
  );
}
