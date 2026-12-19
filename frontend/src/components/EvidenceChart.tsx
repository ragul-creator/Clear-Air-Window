import { useEffect, useRef } from 'react';
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, LegendComponent, AriaComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
echarts.use([LineChart, GridComponent, TooltipComponent, LegendComponent, AriaComponent, CanvasRenderer]);

interface Props {
  label: string; hours: string[]; unit: string;
  series: { name: string; values: (number | null)[]; color: string }[];
}
export default function EvidenceChart({ label, hours, unit, series }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current);
    chart.setOption({
      aria: { enabled: false },
      animation: false,
      legend: { top: 0 },
      tooltip: { trigger: 'axis', valueFormatter: (v: unknown) => v == null ? 'Unavailable' : `${v} ${unit}` },
      grid: { left: 12, right: 16, top: 46, bottom: 18, containLabel: true },
      xAxis: { type: 'category', data: hours, boundaryGap: false },
      yAxis: { type: 'value', name: unit, min: 0 },
      series: series.map(s => ({ type: 'line', name: s.name, data: s.values, connectNulls: false, symbolSize: 6, itemStyle: {color:s.color}, lineStyle:{color:s.color} })),
    });
    const resize = () => chart.resize();
    window.addEventListener('resize', resize);
    return () => { window.removeEventListener('resize', resize); chart.dispose(); };
  }, [hours, unit, series]);
  return <div role="img" aria-label={label}><div ref={ref} style={{width:'100%',height:280}} /></div>;
}
