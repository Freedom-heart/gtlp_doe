function [dose2z,dose2phi,phi2z,z2phi] = get_phys(DoeParm,upsampling)
% dose2z: 
% 物理模拟，从dose到形貌
%   input: dose
%   output: z (height)
% dose2phi:
% 物理模拟，从dose到相位
%   input: dose
%   output: phase
% upsampling: 上采样倍数，dose2z，dose2phi函数会进行上采样
if nargin<2
    upsampling = 1;
end

% load gt file
addpath([DoeParm.calPath,'function_bmp'])
load([DoeParm.calPath, DoeParm.gtFile]);
% load lp file
load([DoeParm.calPath,DoeParm.lpFile]);

[~,dose_fun] = gt_load(gt_model);
res_fun = @(x) arrayfun(@(x) (x<=lp_model.f_max).*lp_model.mtf_fit(x),  x);
% lp_fun = @(x) arrayfun(@(x) 1./lp_model.mtf_fit(x),x);

% physical model
dep2z = @(x) max(x,[],"all")-x+min(x,[],"all");
dose2z = @(x) dep2z(phys_model(x,DoeParm.pixelSize,dose_fun,res_fun,upsampling)); 
z2phi = @(x) x/(DoeParm.lambda/(DoeParm.n-1))*2*pi;
phi2z = @(x) x/2/pi*(DoeParm.lambda/(DoeParm.n-1));
dose2phi = @(x) z2phi(dose2z(x)); 
end

function depth = phys_model(dose,pitch,dose_fun,res_fun,upsampling)
if nargin<5
    upsampling = 1;
end
N = size(dose);
if min(N)==1
    % 识别出1*N或N*1的1D情况
    N = max(N);
end
if numel(N)>1
    % 2D
    % 2D FFT
    Dose = fftshift(fft2(dose));
    df = 1./N/pitch;
    % upsampling by zero padding
    M = N*upsampling;
    ord_list = ind2ord(1:prod(N),N);
    index = ord2ind(ord_list,M);
    Dose2 = zeros(M);
    Dose2(index) = Dose;
    % apply lp transfer func
    f0 = ind2ord(1:prod(M),M).*df;
    f0_amp = reshape(sqrt(f0(:,1).^2 + f0(:,2).^2),M);
    H = res_fun(f0_amp);
    dose2 = real(ifft2(ifftshift(Dose2.*H)))*prod(M)/prod(N);
    % apply gt
    depth = dose_fun(dose2);
else
    % 1D
    % 1D FFT
    Dose = fftshift(fft(dose));
    df = 1/N/pitch;
    % upsampling by zero padding
    M = N*upsampling;
    ord_list = ind2ord(1:N,N);
    index = ord2ind(ord_list,M);
    Dose2 = zeros(1,M);
    Dose2(index) = Dose;
    % apply lp transfer func
    f0 = ind2ord(1:M,M)*df;
    H = res_fun(abs(f0));
    H(abs(f0)<df/2) = 1;
    dose2 = real(ifft(ifftshift(Dose2.*H)))*M/N;
    % apply gt
    depth = dose_fun(dose2);
end
end