%% ================= 1. GET DEPTH (提取深度信息) =================
clear; close all;
addpath('function_analysis\'); % 确保路径正确

% --- 配置参数 ---
datapath = 'G:\\zb\others\data';
data_subpath = '\20260920\';
gt_filename_pattern = 'gt_ml3_normal_0.6_0.9_160_f0_130s_0920*'; 
dep_name = 'gt0920-ml3-144-130s.mat';
dep_folder = 'G:\\zb\others\fitdata\gt_depth\';
fit_folder = 'G:\\zb\others\fitdata\gt_fit_files\';

% 确保文件夹存在
if ~exist(dep_folder, 'dir'), mkdir(dep_folder); end
if ~exist(fit_folder, 'dir'), mkdir(fit_folder); end

N = 35;             % 周期/点数参数
direction = 1;      % 1:正序, -1:逆序
marker_pos = [1,1]; % [1,1] 表示有 marker

% --- 读取文件 ---
gt_file = dir([datapath, data_subpath, gt_filename_pattern]);
if isempty(gt_file), error('未找到文件，请检查路径'); end
gt_filename = gt_file(1).name;
full_path = [datapath, data_subpath, gt_filename];

disp(['Loading: ', gt_filename]);

% --- 1.1 读取元数据 (dx, dy) ---
fid = fopen(full_path, 'r');
dx = 0.134; dy = 0.134; % 默认值
for i = 1:25 % 通常在前20行
    line_str = fgetl(fid);
    if contains(line_str, 'X resolution (Xcv)')
        dx = str2double(extractAfter(line_str, '='));
    elseif contains(line_str, 'Y resolution (Ycv)')
        dy = str2double(extractAfter(line_str, '='));
    end
end
fclose(fid);
disp(['Resolution: dx=', num2str(dx), ', dy=', num2str(dy)]);

% --- 1.2 读取高度数据 ---
% 假设数据从19行开始
raw_data = readmatrix(full_path, 'NumHeaderLines', 19);
Z0 = raw_data(:, 2:end); % 第一列通常是Y坐标，后面是Z矩阵
Z0 = Z0';

% 生成坐标网格 (仅用于显示)
[rows, cols] = size(Z0);
x_axis = (0:cols-1) * dx;
y_axis = (0:rows-1) * dy;

% --- 1.3 交互式画线取样 ---
figure('Name', 'Step 1: Draw Profile Line', 'NumberTitle', 'off');
imagesc(x_axis, y_axis, Z0); 
axis image; colorbar;
title(['请在图上沿着测量方向画一条线 (双击结束)']);
xlabel('X (um)'); ylabel('Y (um)');

% 使用 imline 进行交互，比 ginput 更直观
h = imline(gca); 
position = wait(h); % 等待用户双击确认
close(gcf);

% 提取线段坐标
x_pts = position(:,1); 
y_pts = position(:,2);

% 使用 improfile 提取截面数据
% 自动计算插值点的数量，保证分辨率
len_pixel = sqrt(sum(diff(position).^2, 2)); % 像素距离
numPoints = round(1.5 * max(len_pixel));     % 稍微过采样以保证平滑
[cx, cy, c] = improfile(x_axis, y_axis, Z0, x_pts, y_pts, numPoints);

% 计算沿着路径的实际物理距离 (x)
dist_steps = sqrt(diff(cx).^2 + diff(cy).^2);
x_profile = [0; cumsum(dist_steps)];
z_profile = c;

% --- 1.4 简单去倾斜 (Leveling) ---
% 假设线段的起点和终点应该在同一平面上 (基底)
% 如果不需要去倾斜，注释掉下面 3 行
p = polyfit([x_profile(1), x_profile(end)], [z_profile(1), z_profile(end)], 1);
trend = polyval(p, x_profile);
z_profile = z_profile - trend;

% 预览提取结果
figure('Name', 'Profile Preview');
plot(x_profile, z_profile); grid on;
title('提取的截面轮廓 (已去倾斜)');
xlabel('Distance (um)'); ylabel('Height');
disp('按任意键继续处理...');
pause(1); close(gcf);

% --- 1.5 调用 get_gt 进行分析 ---
% 注意：get_gt 可能需要行向量
[dep_list_tmp] = get_gt(x_profile', z_profile', N, direction, marker_pos);

% 后处理
dep_list_tmp = dep_list_tmp - min(dep_list_tmp);
dep_list = dep_list_tmp;
dep_list(dep_list < 0) = 0;

[dose, dep_list] = delete_gt(dep_list);

% 保存
save([dep_folder, dep_name], 'dose', 'dep_list');
disp(['Saved depth data to: ', dep_folder, dep_name]);


%% ================= 2. FITTING GT (拟合曲线) =================
disp('--- Starting Fitting Process ---');

% 加载刚才保存的数据
load([dep_folder, dep_name]);

z0 = dep_list(:);
x0 = dose(:);
dep_max = max(z0);

% --- 2.1 选择有效数据范围 ---
figure('Name', 'Step 2: Select Valid Range');
plot(z0, '.-', 'MarkerSize', 10);
grid minor;
title('请点击两点选择有效数据的范围 (X轴范围)');
ylabel('Depth'); xlabel('Index');

[x_click, ~] = ginput(2);
x_click = sort(x_click);
idx_start = max(1, floor(x_click(1)));
idx_end = min(length(z0), ceil(x_click(2)));
close(gcf);

% 截取数据
z0 = z0(idx_start:idx_end);
x0 = x0(idx_start:idx_end);

% --- 2.2 GT 拟合 (Depth vs Dose) ---
fittype_list = {'poly5','poly6','poly7','poly8','poly2','poly3','poly4'};
fit_idx = 1;
ftype = fittype(fittype_list{fit_idx});

while true
    % 拟合
    gt_fit = fit(z0, x0, ftype);
    
    % 计算边界 (0-255 Dose)
    % 寻找 gt_fit(x) = 0 的位置
    x_min_search = fminbnd(@(x) abs(gt_fit(x)), 0, dep_max);
    gt_z_start = gt_fit(x_min_search); % 对应的 Dose 值 (应接近0)
    
    % 寻找 gt_fit(x) = 255 的位置
    x_max_search = fminbnd(@(x) abs(gt_fit(x)-255), 0, dep_max);
    gt_z_end = gt_fit(x_max_search); % 对应的 Dose 值 (应接近255)
    
    % 限制范围
    gt_x_range = sort([x_min_search, x_max_search]);
    
    % 绘图用的临时函数
    fit_plot_func = @(x) (x(:)' > gt_x_range(1) & x(:)' < gt_x_range(2)) .* gt_fit(x)' + ...
                         (x(:)' >= gt_x_range(2)) * 255 + ...
                         (x(:)' <= gt_x_range(1)) * 0;
                     
    z_plot = linspace(0, dep_max, 100);
    x_plot = fit_plot_func(z_plot);

    figure(101);
    plot(z0, x0, '.', 'MarkerSize', 12); hold on;
    plot(z_plot, x_plot, 'r-', 'LineWidth', 1.5); hold off;
    axis tight; grid on;
    xlabel('Depth Level'); ylabel('Dose Level');
    title({['Fitting: ' type(ftype)]; '左键: 下一个模型 | 右键: 上一个模型 | 中键(或回车): 确认并退出'});
    
    [~, ~, button] = ginput(1);
    if isempty(button) || button == 2 % 中键或回车
        break;
    elseif button == 1 % 左键
        fit_idx = mod(fit_idx, length(fittype_list)) + 1;
    else % 右键
        fit_idx = mod(fit_idx - 2, length(fittype_list)) + 1;
    end
    ftype = fittype(fittype_list{fit_idx});
end
close(101);

% 保存 GT 模型参数
gt_x = gt_x_range;
gt_z = [0, 255]; % 简化逻辑，通常边界就是 0 和 255

% --- 2.3 Dose Curve 拟合 (Dose vs Depth) ---
% 这里逻辑类似，反过来拟合
fit_idx = 1;
ftype = fittype(fittype_list{fit_idx});

while true
    dose_fit = fit(x0, z0, ftype);
    
    % 这里的逻辑可以简化，主要是看拟合效果
    x_plot = linspace(0, 255, 100);
    z_plot = dose_fit(x_plot);
    
    figure(102);
    plot(x0, z0, '.', 'MarkerSize', 12); hold on;
    plot(x_plot, z_plot, 'b-', 'LineWidth', 1.5); hold off;
    axis tight; grid on;
    xlabel('Dose Level'); ylabel('Depth Level');
    title({['Dose Curve Fitting: ' type(ftype)]; '左键: 下一个 | 右键: 上一个 | 中键: 确认'});
    
    [~, ~, button] = ginput(1);
    if isempty(button) || button == 2
        break;
    elseif button == 1
        fit_idx = mod(fit_idx, length(fittype_list)) + 1;
    else
        fit_idx = mod(fit_idx - 2, length(fittype_list)) + 1;
    end
    ftype = fittype(fittype_list{fit_idx});
end
close(102);
% 计算 dose_x 和 dose_y (参考旧代码逻辑)
% dose_fit 是 Dose(x) -> Depth(y)
% 我们需要找到 Dose 在 0 到 255 范围内，对应的 Depth 边界

dose_x = zeros(1,2);
dose_y = zeros(1,2);

% 寻找下边界 (通常接近 0)
dose_x(1) = fminbnd(@(x)abs(dose_fit(x)), 0, 255);
dose_y(1) = dose_fit(dose_x(1));

% 寻找上边界 (通常接近最大 Dose 或 255，取决于你的数据逻辑)
% 旧代码逻辑是找 fit(x)=255 或者取数据最大值
% 这里假设我们要找 fit(x) = dep_max 或者 255，根据旧代码逻辑复原：
dose_x(2) = min([max(x0), fminbnd(@(x)abs(dose_fit(x)-255), 0, 255)]);
dose_y(2) = dose_fit(dose_x(2));

% 将计算结果存入结构体
gt_model.dose_x = dose_x;
gt_model.dose_y = dose_y;

% --- 3. 保存最终模型 ---
gt_model.gt_x = gt_x;
gt_model.gt_y = gt_z;
gt_model.gt_fit = gt_fit;
gt_model.dose_fit = dose_fit;
gt_model.dep_max = dep_max;

% 提取系数 (兼容旧代码结构)
names = coeffnames(gt_fit);
gt_model.gt_coeff = zeros(1,length(names));
for jj = 1:length(names), gt_model.gt_coeff(jj) = gt_fit.(names{jj}); end

names = coeffnames(dose_fit);
gt_model.dose_coeff = zeros(1,length(names));
for jj = 1:length(names), gt_model.dose_coeff(jj) = dose_fit.(names{jj}); end

disp('Final Model:');
disp(gt_model);

save([fit_folder, dep_name], 'gt_model');
disp(['Saved model to: ', fit_folder, dep_name]);


% %% compare
% dep_filepath = '.\gt_depth\';
% gt_filepath = '.\gt_fit_files\';
% 
% % gt_filename = {'1021_ml3_5um*','1021_ml3_10um*','1021_ml3_20um*','1021_ml3_40um*','1021_ml3_80um*'};
% gt_filename = {'1018_dwl_5um*','1018_dwl_10um*','1018_dwl_20um*','1018_dwl_40um*','1018_dwl_80um*'};
% % gt_filename = [];
% % for d=[20,35,65]
% %     gt_filename = [gt_filename, {sprintf('*1029*%d*',d)}];
% % end
% 
% figure('Position',[0 0 600 200])
% labels = {};
% % colorList = lines(8);
% ind = 0;
%  colorList = parula(6);
% for i=1:length(gt_filename)
%     gt_file = dir(fullfile(gt_filepath,gt_filename{i}));
%     for j=1:length(gt_file)
%         load(fullfile(gt_filepath,gt_file(j).name));
%         load(fullfile(dep_filepath,gt_file(j).name));
% 
%         dose_x = gt_model.dose_x;
%         dose_y = gt_model.dose_y;
%         dose_fit = gt_model.dose_fit;
% 
%         fit_tmp = @(x) (x(:)'>dose_x(1) & x(:)'<dose_x(2)).*...
%             dose_fit(x)'+...
%             (x(:)'>=dose_x(2))*dose_y(2)+...
%             (x(:)'<=dose_x(1))*dose_y(1);
% 
%         x2 = linspace(0,255,100);
%         z2 = feval(fit_tmp,x2);
% 
%         % 使用第i种颜色，确保点线使用相同颜色
%         color = colorList((i-1)*length(gt_file)+j, :);
%         hold on
% 
%         % plot(x2,z2,'-','Color', color)
%         % plot(dose,dep_list,'.', 'Color', color)
%         % labels = [labels,gt_file(j).name,{''}];
% 
%         ind = ind+1;
%         plot(dose,dep_list,'x-', 'Color', color,'LineWidth',0.7)
%         labels = [labels,gt_file(j).name];
%     end
% end
% legend(labels,'Interpreter','none','Location','best')
% grid on
% % grid minor
% axis tight
% xlabel('Dose Level')
% ylabel('Depth / μm')
% box on;  