function DoeParm = init_blazed_E2E()
DoeParm.prefix = 'tmp';
DoeParm.suffix = '_blz_E2E_65';
DoeParm.gpu = true;
% Blazed DOE 偏角参数
% 沿x方向角度/周期只能选一个定义
% DoeParm.theta = 15; % 沿x方向偏转角
DoeParm.period = 6; % 沿x方向周期

% Blazed DOE 其他参数
DoeParm.y_period = inf; % 沿y方向周期，取inf用于一维优化
DoeParm.lambda = 1.55; % 波长（um）
DoeParm.pixelSize = 0.5; % in um
DoeParm.levels = 255;
DoeParm.n = 1.6;
% 迭代优化参数
DoeParm.max_runs = 500; % 最大迭代次数
DoeParm.N_check = 2; % 迭代显示更新间隔
DoeParm.show_loss = 1; % 是否绘图迭代过程
DoeParm.show_geo = 1; % 是否绘图形貌
DoeParm.show_dose = 1; % 是否绘图dose迭代过程
DoeParm.show_process = 1;
DoeParm.disp_upsampling = 5; % 最终评估衍射效率时进行的上采样倍数

% BMP输出参数
DoeParm.xCellSize = 1500; % in um
DoeParm.xSepSize = 1500; % in um
DoeParm.yCellSize = 1500; % in um
DoeParm.ySepSize = 1500;
% BMP marker
DoeParm.markerWidth = 0;
DoeParm.outerFrameWidth = 0;
DoeParm.outerFrameSep = 40;
DoeParm.fontSize = 80;
% path
DoeParm.bmpPath = '\\TOWER\Optics\Experi_DATA\BMP\';
DoeParm.calPath = '.\';
DoeParm.lpFile = 'lp_fit_files\lp0125-150-65-1.mat';
DoeParm.gtFile = 'gt_fit_files\gt0125-150-65-1.mat';
end