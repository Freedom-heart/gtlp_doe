datapath = '.\20241017\LP-ro-DWL\';
lp_filename = '0-1*';
lp_file = dir(fullfile(datapath,lp_filename));
lp_filename = lp_file(1).name;

% load data
data = readmatrix(fullfile(datapath,lp_filename));

%%
x0 = data(25:end,1)';
z0 = -data(25:end,2)';
dx = mean(diff(x0));

figure('Position',[0,100,1000,400])
plot(z0)
title('输入最前的参考零位置')
[zero_pos1,~] = ginput(1);
title('输入最后的参考零位置')
[zero_pos2,~] = ginput(1);
close(gcf)
% detrend
trend = (1:length(z0))/(zero_pos1-zero_pos2) * (z0(round(zero_pos1))-z0(round(zero_pos2))) + z0(round(zero_pos2));
z0 = z0 - trend;
z0 = z0 - z0(round(zero_pos1));
plot(x0,z0)

% title('点击两次选择横轴范围')
% % 使用 ginput 函数让用户点击图上的两个点，获取横轴的范围
% [x_clicks, ~] = ginput(2);  % 获取两次鼠标点击的 x 坐标
% x_min = min(x_clicks);  % 取两次点击的最小值作为新范围的起点
% x_max = max(x_clicks);  % 取两次点击的最大值作为新范围的终点
% 
% % 根据选定的横轴范围截取原始数据
% indices = x0 >= x_min & x0 <= x_max;
% x0 = x0(indices);
% z0 = z0(indices);
% 
% % 清空图像，并重新绘制截取范围内的数据
% clf;  % 清空当前图窗
% plot(x0, z0);

title(fullfile(datapath,lp_filename))
xlabel('x')
ylabel('z')
axis tight