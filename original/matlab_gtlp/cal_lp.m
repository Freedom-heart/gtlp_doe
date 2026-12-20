function cal_lp

% Fitting LP file
datapath = 'G:\\zb\others\data';
data_subpath = '\20260920\';

lp_filename = 'lp_ml3_normal_0.6_0.9_160_f0_130s_0920*'; 
lp_name = 'lp_ml3_normal_06_144_f0_0920.mat';
dep_name = 'gt0920-ml3-144-130s.mat';

is_flip = 0;

lp_filepath = 'G:\\zb\others\fitdata\lp_depth\';
lp_fitpath = 'G:\\zb\others\fitdata\lp_fit_files\';
gt_filepath = 'G:\\zb\others\fitdata\gt_fit_files\';

amp0 = 0.25;

% [FIX] 加入 data_subpath，与第一段代码保持一致
lp_file = dir([datapath, data_subpath, lp_filename]);
if isempty(lp_file)
    error('未找到数据文件，请检查路径 datapath、data_subpath 和 lp_filename');
end
lp_filename = lp_file(1).name;

addpath('function_analysis\')
gt_file = dir(fullfile(gt_filepath, dep_name));
if isempty(gt_file)
    error('未找到GT文件，请检查路径 gt_filepath');
end
gt_file = fullfile(gt_file(1).folder, gt_file(1).name);
load(gt_file, "gt_model")

% Column clip
PeakProm = [0.005,0.02,0.03,0.06,0.1,...
            0.2,0.2,0.3,0.3,0.3,0.3];
period_list = [2,3,4,5,6,    8,10,16,60];
num_col = length(period_list);
f0 = 1./period_list;
f_max = 1/min(period_list);

% [FIX] 加入 data_subpath，构建完整路径
data = readmatrix([datapath, data_subpath, lp_filename]);
x0 = data(25:end,1)';
z0 = -data(25:end,2)';
if is_flip
    z0 = z0(end:-1:1);
end
dx = mean(diff(x0));

disp('程序暂停：请在弹出的窗口中点击两个点进行去趋势...');
figure('Position',[0,100,1000,400])
plot(z0)
title('【第一步】请点击：输入最前的参考零位置')
[zero_pos1,~] = ginput(1);
title('【第二步】请点击：输入最后的参考零位置')
[zero_pos2,~] = ginput(1);
close(gcf)
disp('坐标获取成功，继续运行...');

% detrend
trend = (1:length(z0))/(zero_pos1-zero_pos2) ...
      * (z0(round(zero_pos1))-z0(round(zero_pos2))) ...
      + z0(round(zero_pos2));
z0 = z0 - trend;
z0 = z0 - z0(round(zero_pos1));

% find peak
[amp_raw, pk_ind] = get_amp(x0, z0, num_col, PeakProm);
% apply GT^{-1}
amp_gt = adjust_amp(x0, z0, gt_model, pk_ind);
% get LP curve
[mod_list, lp_list] = get_lp(amp_gt, amp0);

mod = mod_list;
if ~exist(lp_filepath, 'dir'), mkdir(lp_filepath); end
save([lp_filepath, lp_name], 'f0', "mod");

% fit LP model
load([lp_filepath, lp_name], 'f0', "mod")
mod_list = mod / max(mod);
lp_list = 1 ./ mod_list;
f_max = f0(1);

figure
options = {'exp2','exp1','power1','power2','poly2','poly3','poly5'};
c = uicontrol('Style', 'popupmenu', 'String', options, ...
    'Position', [20 50 100 20], 'Callback', @selectOption);
selectOption(c, []);

    function selectOption(src, event)
        val = c.Value;
        str = c.String;
        ftype = fittype(str{val});

        mtf_fit = fit(f0(:), 1./lp_list(:), ftype);

        f2 = linspace(1e-3, f_max, 50);
        a2 = mtf_fit(f2);
        yyaxis("left")
        plot(f0, mod_list, '*')
        hold on
        plot(f2, a2, '--')
        xlabel('Spatial Freq. / um^{-1}')
        ylabel('MTF')
        a2 = 1 ./ mtf_fit(f2);
        hold off

        yyaxis("right")
        semilogy(f0, lp_list, '*')
        hold on
        semilogy(f2, a2, '--')
        xlabel('Spatial Freq. / um^{-1}')
        ylabel('LP factor')
        hold off

        % save model
        names = coeffnames(mtf_fit);
        lp_model.mtf_coeff = zeros(1, length(names));
        for ii = 1:length(names)
            lp_model.mtf_coeff(ii) = mtf_fit.(names{ii});
        end
        lp_model.mtf_fit  = mtf_fit;
        lp_model.f_max    = f_max;
        lp_model.fit_type = str{val};
        disp(lp_model)

        if ~exist(lp_fitpath, 'dir'), mkdir(lp_fitpath); end
        save([lp_fitpath, lp_name], 'lp_model');
        disp(['Saved: ' lp_name])
    end

end

%% 查看 LP 标定结果
% clear; close all;
% 
% % ===== 1. 加载数据 =====
% lp_data = load('E:\xyp\lp_depth\lp0319-dwl-70-110s.mat');       % 含 f0, mod
% lp_fit  = load('E:\xyp\lp_fit_files\lp0319-dwl-70-110s.mat');   % 含 lp_model
% 
% f0  = lp_data.f0;
% mod = lp_data.mod;
% mod_norm = mod / max(mod);   % 归一化调制度
% lp_list  = 1 ./ mod_norm;   % LP 因子
% 
% lp_model = lp_fit.lp_model;
% mtf_fit  = lp_model.mtf_fit;
% f_max    = lp_model.f_max;
% 
% % ===== 2. 画图 =====
% f_dense = linspace(1e-3, f_max, 200);
% 
% figure('Position', [200, 200, 800, 450]);
% 
% % 左轴：MTF
% yyaxis left
% plot(f0, mod_norm, 'o', 'MarkerSize', 8, 'LineWidth', 1.5); hold on;
% plot(f_dense, mtf_fit(f_dense), '--', 'LineWidth', 1.5); hold off;
% ylabel('MTF (归一化调制度)');
% ylim([0, 1.1]);
% 
% % 右轴：LP 因子
% yyaxis right
% semilogy(f0, lp_list, 's', 'MarkerSize', 8, 'LineWidth', 1.5); hold on;
% semilogy(f_dense, 1./mtf_fit(f_dense), '--', 'LineWidth', 1.5); hold off;
% ylabel('LP 因子 (1/MTF)');
% 
% xlabel('空间频率 (μm^{-1})');
% % title(['MTF 拟合结果  —  模型: ', lp_model.fit_type]);
% legend('MTF 数据', 'MTF 拟合', 'LP 数据', 'LP 拟合', 'Location', 'best');
% grid on;
% 
% set(gca, 'LineWidth', 2, 'FontSize', 16);
% 
% % ===== 3. 顺便打印模型参数 =====
% disp('===== LP Model =====');
% disp(lp_model);