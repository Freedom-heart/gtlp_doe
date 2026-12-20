function DoeParm = init_splitter()
DoeParm.prefix = '0125';
DoeParm.suffix = '_splt_inv_65';
% system param.
DoeParm.pixelSize = 0.5; % in um
DoeParm.levels = 255;
% DOE 分束器参数
DoeParm.theta = 15; % 分束FOV半角
DoeParm.lambda = 1.55; % 波长（um）
DoeParm.orders = ceil(linspace(1,30,3)); % 需要优化的特定级次
DoeParm.N_order = 40; % 分束总级次数目
DoeParm.n = 1.6;
% DOE 物理参数
% 单个cell大小 = unitSize*pixelSize
% 单个周期包括 N_Fourier个Cell
DoeParm.N_Fourier = 100; 
DoeParm.unitSize = 1; % sampling size（与pixelSize相比的单元比例）
DoeParm.runTimes = 1000; % 迭代次数
DoeParm.N_step = 255; % 随机优化量化台阶数(精度)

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
DoeParm.bmpPath = '.\BMP\';
DoeParm.calPath = '\\tower\optics\Projects\DLW-proj\Analysis\';
DoeParm.lpFile = 'lp_fit_files\lp0125-150-65.mat';
DoeParm.gtFile = 'gt_fit_files\gt0125-150-65.mat';
end