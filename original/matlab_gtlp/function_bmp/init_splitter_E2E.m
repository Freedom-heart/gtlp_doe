function DoeParm = init_splitter_E2E()
DoeParm.prefix = '0222';
DoeParm.suffix = '_splt6_E2E';
DoeParm.gpu = false;
% DOE 分束器参数
% 单个周期包括 N_Fourier个像素
DoeParm.N_Fourier = [1,50];
DoeParm.orders = [-2,-1,0,1,2];
% ord_y = [0;0;0];
% ord_x = [-1;0;1];
% DoeParm.orders = [ord_y(:),ord_x(:)]; % 需要优化的特定级次
% [ord_x,ord_y]=meshgrid([-10,0,10]);
% DoeParm.orders = [ord_y(:),ord_x(:)]; % 需要优化的特定级次

% DOE 物理参数
DoeParm.lambda = 0.65; % 波长（um）
DoeParm.n = 1.62; % 折射率
DoeParm.pixelSize = 0.5; % in um
DoeParm.levels = 255;

% 迭代参数
DoeParm.max_runs = 500; % 迭代次数
DoeParm.show_geo = 1; % 是否绘图形貌
DoeParm.N_check = 4; % 迭代显示更新间隔
DoeParm.show_loss = 1; % 是否绘图迭代过程
DoeParm.show_dose = 1; % 是否绘图dose迭代过程
DoeParm.show_process = 1;
DoeParm.disp_upsampling = 1; % 最终评估衍射效率时进行的上采样倍数

% BMP输出参数
% size
DoeParm.xCellSize = 1500; % in um
DoeParm.xSepSize = 1500; % in um
DoeParm.yCellSize = 1500; % in um
DoeParm.ySepSize = 1500;
% marker
DoeParm.markerWidth = 0;
DoeParm.outerFrameWidth = 0;
DoeParm.outerFrameSep = 40;
DoeParm.fontSize = 100;
% path
DoeParm.bmpPath = '\\TOWER\Optics\Experi_DATA\BMP\';
DoeParm.calPath = '.\';
DoeParm.lpFile = 'lp_fit_files\lp1122-1-1225-168-100s.mat';
DoeParm.gtFile = 'gt_fit_files\gt0217-1-119-115s.mat';
% 测试物理模型
load([DoeParm.calPath, DoeParm.gtFile]);
load([DoeParm.calPath,DoeParm.lpFile]);
[~,dose_fun] = gt_load(gt_model);
res_fun = @(x) arrayfun(@(x) (x<=lp_model.f_max).*lp_model.mtf_fit(x),  x);
figure
subplot(211)
plot(0:255,dose_fun(0:255))
title('GT')
subplot(212)
plot(linspace(0,1,100),res_fun(linspace(0,1,100)))
xlabel('freq um^{-1}')
title('MTF')
end