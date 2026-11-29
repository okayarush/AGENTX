// The app's own drawn product art (demo_ui/garments.js).
import React from 'react';
import '../../demo_ui/garments.js';
import {Product} from './data';

export const ProductArt: React.FC<{item: Product; width: number; height: number}> = ({item, width, height}) => {
  const html = (window as any).ProductArt.svg(item, 'front', {card: true}).replace('<svg ', '<svg width="100%" height="100%" ');
  return <div style={{width, height}} dangerouslySetInnerHTML={{__html: html}} />;
};
