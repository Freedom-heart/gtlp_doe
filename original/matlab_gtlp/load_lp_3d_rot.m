%% load

datapath = '.\20241021\';
lp_filename = '*lp-ml3*';
lp_file = dir(fullfile(datapath,lp_filename));
lp_filename = lp_file(1).name;

% load data

fid = fopen(fullfile(datapath,lp_filename), 'r');
% 读取前18行，提取关键参数
for i = 1:18
    line = fgetl(fid);
    if contains(line, 'X resolution (Xcv)')
        dx = str2double(extractAfter(line, '='));
    elseif contains(line, 'Y resolution (Ycv)')
        dy = str2double(extractAfter(line, '='));
    end
end
% 关闭文件
fclose(fid);

data = readmatrix(fullfile(datapath,lp_filename));
data = data(:,2:end);
%% 绘制，截取
[nRows, nCols] = size(data);
x = (0:nCols-1) * dx;
y = (0:nRows-1) * dy;
[X0, Y0] = meshgrid(x, y);


% 鼠标选择两点以划线
figure;
imagesc(data); colormap('gray')
h = imline(gca); position = wait(h); close
x_put = position(:,1); y_put = position(:,2);
numPoints = 10000; % 可以调整点的数量
data_line = improfile(data, x_put, y_put, numPoints);
x_line = sqrt((dx*linspace(x_put(1),x_put(2),numPoints)).^2 +...
              (dy*linspace(y_put(1),y_put(2),numPoints)).^2);
plot(x_line,data_line)

