import React from 'react';
import { useLocation, useOutlet } from '@umijs/max';
import MedicalLayout from './MedicalLayout';

export default function Layout() {
  const { pathname } = useLocation();
  const outlet = useOutlet();
  if (['/', '/analysis', '/replay'].includes(pathname)) return outlet;
  return <MedicalLayout />;
}
