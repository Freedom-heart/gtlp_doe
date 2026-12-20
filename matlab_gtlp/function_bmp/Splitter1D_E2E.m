function [levels,orders] = Splitter1D_E2E(DoeParm)
%% Optimization
N = DoeParm.N_Fourier;
% 物理模型
[~,dose2phi] = get_phys(DoeParm);
period = N*DoeParm.pixelSize;

% initial value (normalized)
if DoeParm.gpu
    x0 = round(255*rand(N,"gpuArray"));
    disp('GPU on!')
else
    x0 = round(255*rand(N));
    disp('GPU off!')
end
% start Random Search
loss_func = @(x) loss_func_fft(dose2phi,x,DoeParm.orders);
% Direct Binary Search
levels = DBS(loss_func,x0,DoeParm);
orders = DoeParm.orders;
%% show results
% show optimized profile
figure
t = tiledlayout('flow','TileSpacing','compact');
[phi,pitch] = plot_levels(levels,DoeParm,t);
plot_diffraction_fft(phi,pitch,DoeParm.lambda,DoeParm.orders,'linear',[-60,60],t)
end

