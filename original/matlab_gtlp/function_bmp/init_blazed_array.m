function DoeParm = init_blazed_array()
DoeParm.prefix = 'array';
DoeParm.suffix = '_blz_65';

% Blazed DOE 偏角参数
% 最大角度范围
DoeParm.theta = 30/2;
% 总宽
DoeParm.width = 8; % in mm
% Y点数 [10-15]
DoeParm.Ny = 15;
% 条尺寸
DoeParm.xCellSize = 30; % in um
DoeParm.yCellSize = 8000; % in um
% 波长范围（um）
DoeParm.lambda = [1.5,1.6]; 

% Blazed DOE 其他参数
DoeParm.pixelSize = 0.5; % in um
DoeParm.levels = 255;
DoeParm.n = 1.6;
% 迭代优化参数
DoeParm.max_runs = 450; % 最大迭代次数
DoeParm.N_check = 50; % 迭代显示更新间隔
DoeParm.show_loss = 0; % 是否绘图迭代过程
DoeParm.show_geo = 0; % 是否绘图形貌
DoeParm.show_dose = 0; % 是否绘图dose迭代过程
DoeParm.show_process = 0; % 是否输出文字进度
DoeParm.disp_upsampling = 2; % 最终评估衍射效率时进行的上采样倍数

% BMP输出参数
DoeParm.xSepSize = 0; % in um
DoeParm.ySepSize = 200;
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