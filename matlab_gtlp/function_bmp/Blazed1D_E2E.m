function [levels,DE_abs,DE_rel] = Blazed1D_E2E(DoeParm,period_max,t)
% t: tiledlayout 元素，用于画图
% period_max: 最大非截断允许周期
if nargin<2
    period_max = inf;
end
%% blazed param.
% 计算:
%  1.  period 或 theta_target
%  2.  M： 单个period像素数
if isfield(DoeParm,'period')
    direction = sign(DoeParm.period);
    DoeParm.period = abs(DoeParm.period);
    if isinf(DoeParm.period)
        levels = 0;
        DE_abs = 1;
        DE_rel = 1;
        return
    end
    M = round(DoeParm.period/DoeParm.pixelSize);
    theta_target = num2str(asind(DoeParm.lambda/(M*DoeParm.pixelSize)));
    disp(['Modified Period: ' num2str(M*DoeParm.pixelSize)])
    disp(['Theta: ' num2str(theta_target),' deg'])
elseif isfield(DoeParm,'theta')
    direction = sign(DoeParm.theta);
    DoeParm.theta = abs(DoeParm.theta);
    M = DoeParm.lambda/sind(DoeParm.theta)/DoeParm.pixelSize;
    tmp(1) = asind(DoeParm.lambda/(ceil(M)*DoeParm.pixelSize));
    tmp(2) = asind(DoeParm.lambda/(floor(M)*DoeParm.pixelSize));
    [~,index] = min(DoeParm.theta-tmp);
    theta_target = tmp(index);
    M = round(DoeParm.lambda/sind(tmp(index))/DoeParm.pixelSize);
    disp(['Modified Theta: ' num2str(theta_target),' deg'])
    disp(['Period: ' num2str(M*DoeParm.pixelSize)])
    if (theta_target==0)
        levels = 0;
        DE_abs = 1;
        DE_rel = 1;
        return
    end
else
    error('No input theta & period defined...') 
end

%% Optimization
% loss function with 3 input arguments
% 物理模型
[~,dose2phi] = get_phys(DoeParm);
period = M*DoeParm.pixelSize;
% 逆向模型
[~,phi2dose] = get_inverse_phys(DoeParm);
% 相位
phi = linspace(0,2*pi,M);
DoeParm.orders = direction;
if direction<0
    phi = flip(phi);
end
% inverse model
levels0 = phi2dose(phi);
if period>period_max
    levels = levels0;
else
    % 优化初值
%     x0 = levels0;
    x0 = round(255*rand(1,M));
    DoeParm.orders = direction;
    % generate Loss Func.
    loss_func = @(x) loss_func_fft(dose2phi,x,DoeParm.orders);
    % Direct Binary Search
    levels = DBS(loss_func,x0,DoeParm);
end
%% show results
% optimized profile
phi = dose2phi(levels);
I = diffraction_fft(phi);
DE_abs = I(ord2ind(DoeParm.orders,M));
[~,ord_ind] = prop_orders(DoeParm.lambda,DoeParm.pixelSize,M);
DE_rel = DE_abs/sum(I(ord_ind),'all');
disp('Done!')
disp(['Abs. DE: ' num2str(DE_abs) '; Rel. DE: ' num2str(DE_rel)])
if nargin==3
    % show 
    [phi,pitch] = plot_levels(levels,DoeParm,t);
    plot_diffraction_fft(phi,pitch,DoeParm.lambda,DoeParm.orders,'linear',[-60,60],t)
    drawnow
end
end


