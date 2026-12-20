function [period,pattern,index] = find_period(pattern,pitch)
% 分析bmp中的周期
% 输出单周期大小period
% 输出截取N个周期后的pattern
if nargin<2
    pitch = 0.5; % 像素大小：0.5um
end
fs = 1/pitch;

% 补足nan
x =  1:length(pattern);
nan_index = isnan(pattern);
if sum(nan_index)>0
    pattern = interp1(x(~nan_index),pattern(~nan_index),x);
end

% 输入起点
fig = figure('Position',[100 100 700 350]);
plot(pattern)
title('输入精确起点/大致终点（略后）')
[x_pos,~] = ginput(2);
close(fig)
x_pos = sort(x_pos,'ascend');
index = round(x_pos(1)):round(x_pos(2));
pattern = pattern(index);

% 频域分析
pattern_norm = pattern - mean(pattern);
[pxx,f] = periodogram(pattern_norm,[],[],fs);
[M,I] = max(pxx);
period = 1/(f(I));
figure('Position',[100 100 300 200]);
plot(f,pxx), hold on
plot(f(I),M,'*')
xlabel('Frequency (cycles/um)')
ylabel('Magnitude')
disp(['Period: ',num2str(period),' um'])

% 按周期截取
N = floor((index(end)-index(1))*pitch / period);
index = 1:(1+round(N*period/pitch));
pattern = pattern(index);
end 

