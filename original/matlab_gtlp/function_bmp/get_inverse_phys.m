function [z2dose,phi2dose,phi2z,z2phi] = get_inverse_phys(DoeParm,amp_max)
if nargin<2
    amp_max = 4;
end

% load gt file
addpath([DoeParm.calPath,'function_bmp'])
load([DoeParm.calPath, DoeParm.gtFile]);
[gt_fun,~] = gt_load(gt_model);
% load lp file
load([DoeParm.calPath,DoeParm.lpFile]);
% res_fun = @(x) arrayfun(@(x) 1./lp_model.lp_fit(x),x);
lp_fun = @(x) arrayfun(@(x) lp_model.lp_fit(x),x);
% aux. fun
dep2dose = @(x) inverse_model(x,DoeParm.pixelSize,gt_fun,lp_fun,amp_max);
z2phi = @(x) x/(DoeParm.lambda/(DoeParm.n-1))*2*pi;
phi2z = @(x) x/2/pi*(DoeParm.lambda/(DoeParm.n-1));
z2dep = @(x) max(x,[],"all")-x;
% inverse model
z2dose = @(x) dep2dose(z2dep(x));
phi2dose = @(x) z2dose(phi2z(x));
end

function dose = inverse_model(depth,pitch,gt_fun,lp_fun,amp_max)
N = size(depth);
if min(N)==1
    % 识别出1*N或N*1的1D情况
    N = max(N);
end
if numel(N)>1
    % 2D
    % apply gt^-1
    dose = gt_fun(depth);
    % 2D FFT
    Dose = fftshift(fft2(dose));
    df = 1./N/pitch;
    % apply lp transfer func
    f0 = ind2ord(1:prod(N),N).*df;
    f0_amp = reshape(sqrt(f0(:,1).^2 + f0(:,2).^2),N);
    H = lp_fun(f0_amp);
    H(f0_amp<df/2) = 1;
    H(H>amp_max) = amp_max;
    dose = real(ifft2(ifftshift(Dose.*H)));
else
    % 1D
    % apply gt^-1
    dose = gt_fun(depth);
    % 1D FFT
    Dose = fftshift(fft(dose));
    df = 1/N/pitch;
    % apply lp transfer func
    f0 = ind2ord(1:N,N)*df;
    H = lp_fun(abs(f0));
    H(abs(f0)<df/2) = 1;
    H(H>amp_max) = amp_max;
    dose = real(ifft(ifftshift(Dose.*H)));
end
dose(dose>255) = 255;
dose(dose<0) = 0;
end