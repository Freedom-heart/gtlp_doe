

% 调整 figure 尺寸为 100x100
set(gcf, 'Position', [100, 100, 100, 100]);  % [x, y, width, height]

% 获取当前 x 和 y 轴的范围
xLimits = get(gca, 'XLim');
yLimits = get(gca, 'YLim');

% 获取原始的 x 和 y 轴刻度
xTicks = get(gca, 'XTick');
yTicks = get(gca, 'YTick');

% 计算新的刻度标签，使其从 0 开始
xTickLabels = xTicks - xTicks(1);
yTickLabels = yTicks - yTicks(1);

% 设置新的 x 和 y 轴刻度标签
set(gca, 'XTick', xTicks, 'XTickLabel', xTickLabels);
set(gca, 'YTick', yTicks, 'YTickLabel', yTickLabels);
colorbar